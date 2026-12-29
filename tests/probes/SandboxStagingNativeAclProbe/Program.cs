using System;
using System.IO;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;

[SupportedOSPlatform("windows")]
internal static class Program
{
    private const uint FILE_READ_ATTRIBUTES = 0x80;
    private const uint FILE_ADD_FILE = 0x2;
    private const uint SYNCHRONIZE = 0x100000;
    private const uint FILE_SHARE_ALL = 7;
    private const uint OPEN_EXISTING = 3;
    private const uint FILE_FLAG_BACKUP_SEMANTICS = 0x02000000;

    private const uint FILE_CREATE = 2;
    private const uint FILE_NON_DIRECTORY_FILE = 0x40;
    private const uint FILE_SYNCHRONOUS_IO_NONALERT = 0x20;
    private const uint OBJ_CASE_INSENSITIVE = 0x40;

    private static readonly IntPtr INVALID_HANDLE_VALUE = new(-1);

    [StructLayout(LayoutKind.Sequential)]
    private struct UNICODE_STRING
    {
        public ushort Length;
        public ushort MaximumLength;
        public IntPtr Buffer;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct OBJECT_ATTRIBUTES
    {
        public int Length;
        public IntPtr RootDirectory;
        public IntPtr ObjectName;
        public uint Attributes;
        public IntPtr SecurityDescriptor;
        public IntPtr SecurityQualityOfService;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct IO_STATUS_BLOCK
    {
        public IntPtr Status;
        public UIntPtr Information;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(
        string name, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);

    [DllImport("ntdll.dll")]
    private static extern int NtCreateFile(
        out IntPtr fileHandle, uint desiredAccess,
        ref OBJECT_ATTRIBUTES objectAttributes,
        out IO_STATUS_BLOCK ioStatusBlock,
        IntPtr allocationSize, uint fileAttributes,
        uint shareAccess, uint createDisposition,
        uint createOptions, IntPtr eaBuffer, uint eaLength);

    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new Exception("FAIL: " + message);

        Console.WriteLine("PASS: " + message);
    }

    private static void CreateRelativeFile(IntPtr directoryHandle, string name)
    {
        IntPtr nameBuffer = Marshal.StringToHGlobalUni(name);
        IntPtr unicodePointer = IntPtr.Zero;
        IntPtr fileHandle = INVALID_HANDLE_VALUE;

        try
        {
            var unicodeName = new UNICODE_STRING
            {
                Length = checked((ushort)(name.Length * 2)),
                MaximumLength = checked((ushort)(name.Length * 2 + 2)),
                Buffer = nameBuffer
            };

            unicodePointer = Marshal.AllocHGlobal(
                Marshal.SizeOf<UNICODE_STRING>());

            Marshal.StructureToPtr(unicodeName, unicodePointer, false);

            var attributes = new OBJECT_ATTRIBUTES
            {
                Length = Marshal.SizeOf<OBJECT_ATTRIBUTES>(),
                RootDirectory = directoryHandle,
                ObjectName = unicodePointer,
                Attributes = OBJ_CASE_INSENSITIVE
            };

            int status = NtCreateFile(
                out fileHandle,
                FILE_READ_ATTRIBUTES | FILE_ADD_FILE | SYNCHRONIZE,
                ref attributes,
                out IO_STATUS_BLOCK ioStatus,
                IntPtr.Zero,
                0x80,
                FILE_SHARE_ALL,
                FILE_CREATE,
                FILE_NON_DIRECTORY_FILE | FILE_SYNCHRONOUS_IO_NONALERT,
                IntPtr.Zero,
                0);

            Console.WriteLine(
                $"NtCreateFile status: 0x{unchecked((uint)status):X8}");

            Check(status == 0, "handle-relative file creation succeeded");

            Check(
                fileHandle != IntPtr.Zero &&
                fileHandle != INVALID_HANDLE_VALUE,
                "created file handle is valid");
        }
        finally
        {
            if (fileHandle != INVALID_HANDLE_VALUE &&
                fileHandle != IntPtr.Zero)
                CloseHandle(fileHandle);

            if (unicodePointer != IntPtr.Zero)
                Marshal.FreeHGlobal(unicodePointer);

            Marshal.FreeHGlobal(nameBuffer);
        }
    }

    private static int Main()
    {
        if (!OperatingSystem.IsWindows())
            throw new PlatformNotSupportedException("This probe is Windows-only.");
        Console.WriteLine("=== ACL DELETE_CHILD PROBE ===");
        Console.WriteLine("Architecture: " +
            RuntimeInformation.ProcessArchitecture);

        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "AclWorkspace_" + Guid.NewGuid().ToString("N"));

        string parent = Path.Combine(workspace, "GuardedParent");
        string original = Path.Combine(parent, "Original");
        string moved = Path.Combine(workspace, "MovedOriginal");
        string marker = "created_through_preserved_handle.txt";

        IntPtr directoryHandle = INVALID_HANDLE_VALUE;
        DirectorySecurity? originalAcl = null;
        bool aclCaptured = false;
        bool aclChanged = false;
        bool restoreSucceeded = false;

        try
        {
            Directory.CreateDirectory(original);

            originalAcl = new DirectoryInfo(parent).GetAccessControl();
            aclCaptured = true;

            Console.WriteLine("Workspace: " + workspace);

            directoryHandle = CreateFileW(
                original,
                FILE_READ_ATTRIBUTES | FILE_ADD_FILE | SYNCHRONIZE,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS,
                IntPtr.Zero);

            Check(
                directoryHandle != INVALID_HANDLE_VALUE,
                "original directory opened");

            Console.WriteLine("\n=== APPLY PARENT DELETE_CHILD DENY ===");

            IdentityReference sid = WindowsIdentity.GetCurrent().User ?? throw new InvalidOperationException("Current Windows user SID is unavailable.");


            var denyRule = new FileSystemAccessRule(
                sid,
                FileSystemRights.DeleteSubdirectoriesAndFiles,
                InheritanceFlags.None,
                PropagationFlags.None,
                AccessControlType.Deny);

            DirectorySecurity changedAcl = new DirectoryInfo(parent).GetAccessControl();

            changedAcl.AddAccessRule(denyRule);
            new DirectoryInfo(parent).SetAccessControl(changedAcl);
            aclChanged = true;

            Console.WriteLine(
                "Applied explicit DELETE_CHILD deny to parent for current SID.");

            Console.WriteLine("\n=== ATTEMPT DIRECTORY MOVE ===");

            bool moveSucceeded = false;

            try
            {
                Directory.Move(original, moved);
                moveSucceeded = true;
                Console.WriteLine("MOVE RESULT: SUCCEEDED");
            }
            catch (Exception ex)
            {
                Console.WriteLine("MOVE RESULT: BLOCKED");
                Console.WriteLine(ex.GetType().Name + ": " + ex.Message);
            }

            if (moveSucceeded)
            {
                Check(
                    Directory.Exists(moved),
                    "moved directory exists outside guarded parent");
            }
            else
            {
                Check(
                    Directory.Exists(original),
                    "original directory remains in guarded parent");
            }

            Console.WriteLine("\n=== HANDLE-RELATIVE WRITE ===");

            CreateRelativeFile(directoryHandle, marker);

            string actualDirectory = moveSucceeded ? moved : original;
            string markerPath = Path.Combine(actualDirectory, marker);

            Check(
                File.Exists(markerPath),
                "marker exists in directory referenced by original handle");

            Console.WriteLine("\n=== RESULT ===");

            if (moveSucceeded)
            {
                Console.WriteLine(
                    "Parent DELETE_CHILD deny did not prevent this move.");
                Console.WriteLine(
                    "Further analysis of DELETE rights on the child is required.");
            }
            else
            {
                Console.WriteLine(
                    "Move was blocked under this ACL and API scenario.");
            }

            Console.WriteLine("Workspace preserved: " + workspace);
        }
        catch (Exception ex)
        {
            Console.WriteLine("\nTEST ERROR: " + ex);
            Console.WriteLine("Workspace preserved: " + workspace);
        }
        finally
        {
            if (directoryHandle != INVALID_HANDLE_VALUE)
                CloseHandle(directoryHandle);

            if (aclCaptured && aclChanged && originalAcl is not null)
            {
                try
                {
                    new DirectoryInfo(parent).SetAccessControl(originalAcl);
                    restoreSucceeded = true;
                    Console.WriteLine("ACL RESTORE: SUCCESS");
                }
                catch (Exception ex)
                {
                    Console.WriteLine("ACL RESTORE: FAILED");
                    Console.WriteLine(ex);
                }
            }
            else if (aclCaptured && !aclChanged)
            {
                restoreSucceeded = true;
                Console.WriteLine("ACL RESTORE: NOT NEEDED");
            }

            if (!restoreSucceeded)
                Console.WriteLine("WARNING: ACL restoration was not confirmed.");
        }

        return restoreSucceeded ? 0 : 2;
    }
}
