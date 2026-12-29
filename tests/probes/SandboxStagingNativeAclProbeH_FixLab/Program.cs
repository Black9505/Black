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
    private const uint DELETE_ACCESS = 0x00010000;
    private const int FILE_RENAME_INFO = 3;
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

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool MoveFileExW(
        string existingFileName,
        string newFileName,
        uint flags);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetFileInformationByHandle(
        IntPtr hFile,
        int fileInformationClass,
        IntPtr lpFileInformation,
        uint dwBufferSize);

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

        Console.WriteLine("=== ACL DELETE + DELETE_CHILD PROBE ===");
        Console.WriteLine("Architecture: " +
            RuntimeInformation.ProcessArchitecture);

        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "AclWorkspaceE_" + Guid.NewGuid().ToString("N"));

        string parent = Path.Combine(workspace, "GuardedParent");
        string original = Path.Combine(parent, "Original");
        string moved = Path.Combine(workspace, "MovedOriginal");
        string marker = "created_through_preserved_handle.txt";

        IntPtr directoryHandle = INVALID_HANDLE_VALUE;

        DirectorySecurity? originalParentAcl = null;
        DirectorySecurity? originalChildAcl = null;

        string? originalParentDacl = null;
        string? originalChildDacl = null;

        bool parentAclCaptured = false;
        bool childAclCaptured = false;
        bool parentAclChanged = false;
        bool childAclChanged = false;

        bool parentRestoreSucceeded = false;
        bool childRestoreSucceeded = false;
        bool testSucceeded = false;

        try
        {
            Directory.CreateDirectory(original);

            originalParentAcl =
                new DirectoryInfo(parent).GetAccessControl();

            originalParentDacl =
                originalParentAcl.GetSecurityDescriptorSddlForm(
                    AccessControlSections.Access);

            parentAclCaptured = true;

            originalChildAcl =
                new DirectoryInfo(original).GetAccessControl();

            originalChildDacl =
                originalChildAcl.GetSecurityDescriptorSddlForm(
                    AccessControlSections.Access);

            childAclCaptured = true;

            Console.WriteLine("Workspace: " + workspace);

            directoryHandle = CreateFileW(
                original,
                FILE_READ_ATTRIBUTES | FILE_ADD_FILE | DELETE_ACCESS | SYNCHRONIZE,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS,
                IntPtr.Zero);

            Check(
                directoryHandle != INVALID_HANDLE_VALUE,
                "original directory opened");

            IdentityReference sid =
                WindowsIdentity.GetCurrent().User ??
                throw new InvalidOperationException(
                    "Current Windows user SID is unavailable.");

            Console.WriteLine("\n=== APPLY TWO DENY RULES ===");

            var parentDeny = new FileSystemAccessRule(
                sid,
                FileSystemRights.DeleteSubdirectoriesAndFiles,
                InheritanceFlags.None,
                PropagationFlags.None,
                AccessControlType.Deny);

            DirectorySecurity changedParentAcl =
                new DirectoryInfo(parent).GetAccessControl();

            changedParentAcl.AddAccessRule(parentDeny);
            new DirectoryInfo(parent).SetAccessControl(changedParentAcl);
            parentAclChanged = true;

            Console.WriteLine("Applied parent DELETE_CHILD deny.");

            var childDeny = new FileSystemAccessRule(
                sid,
                FileSystemRights.Delete,
                InheritanceFlags.None,
                PropagationFlags.None,
                AccessControlType.Deny);

            DirectorySecurity changedChildAcl =
                new DirectoryInfo(original).GetAccessControl();

            changedChildAcl.AddAccessRule(childDeny);
            new DirectoryInfo(original).SetAccessControl(changedChildAcl);
            childAclChanged = true;

            Console.WriteLine("Applied child DELETE deny.");

            Console.WriteLine("\n=== ATTEMPT HANDLE-BASED RENAME ===");

            bool moveSucceeded = false;
            bool accessDenied = false;
            bool renameIndeterminate = false;
            int renameWin32Error = 0;

            try
            {
                byte[] fileNameBytes =
                    System.Text.Encoding.Unicode.GetBytes(moved);

                int rootDirectoryOffset =
                    IntPtr.Size == 8 ? 8 : 4;

                int fileNameLengthOffset =
                    rootDirectoryOffset + IntPtr.Size;

                int fileNameOffset =
                    fileNameLengthOffset + sizeof(uint);

                int bufferSize =
                    fileNameOffset + fileNameBytes.Length + 2;

                IntPtr renameInfo =
                    Marshal.AllocHGlobal(bufferSize);

                try
                {
                    byte[] zeroBuffer = new byte[bufferSize];
                    Marshal.Copy(zeroBuffer, 0, renameInfo, bufferSize);

                    Marshal.WriteByte(renameInfo, 0, 0);
                    Marshal.WriteIntPtr(
                        renameInfo,
                        rootDirectoryOffset,
                        IntPtr.Zero);

                    Marshal.WriteInt32(
                        renameInfo,
                        fileNameLengthOffset,
                        fileNameBytes.Length);

                    Marshal.Copy(
                        fileNameBytes,
                        0,
                        IntPtr.Add(renameInfo, fileNameOffset),
                        fileNameBytes.Length);

                    if (!SetFileInformationByHandle(
                        directoryHandle,
                        FILE_RENAME_INFO,
                        renameInfo,
                        (uint)bufferSize))
                    {
                        renameWin32Error = Marshal.GetLastWin32Error();

                        if (renameWin32Error == 5)
                        {
                            accessDenied = true;
                            Console.WriteLine(
                                "HANDLE RENAME RESULT: ACCESS_DENIED (5)");
                        }
                        else
                        {
                            renameIndeterminate = true;
                            Console.WriteLine(
                                "HANDLE RENAME RESULT: INDETERMINATE");
                        }

                        Console.WriteLine(
                            "Win32 error: " + renameWin32Error);

                        Console.WriteLine(
                            new System.ComponentModel.Win32Exception(
                                renameWin32Error).Message);
                    }
                    else
                    {
                        moveSucceeded = true;
                        Console.WriteLine(
                            "HANDLE RENAME RESULT: SUCCEEDED");
                    }
                }
                finally
                {
                    Marshal.FreeHGlobal(renameInfo);
                }
            }
            catch (Exception ex)
            {
                renameIndeterminate = true;
                Console.WriteLine("HANDLE RENAME RESULT: ERROR");
                Console.WriteLine(ex);
            }

            string actualDirectory =
                Directory.Exists(moved) ? moved : original;

            Check(
                Directory.Exists(actualDirectory),
                "original directory object remains accessible");

            Console.WriteLine("\n=== HANDLE-RELATIVE WRITE ===");

            CreateRelativeFile(directoryHandle, marker);

            string markerPath = Path.Combine(actualDirectory, marker);

            Check(
                File.Exists(markerPath),
                "marker exists in directory referenced by original handle");

            Console.WriteLine("\n=== TEST RESULT ===");

            if (moveSucceeded)
            {
                Console.WriteLine(
                    "RESULT: PRE-OPENED DELETE HANDLE RENAMED THE DIRECTORY.");
            }
            else if (accessDenied && !renameIndeterminate)
            {
                Console.WriteLine(
                    "RESULT: HANDLE RENAME RETURNED ACCESS_DENIED.");
            }
            else
            {
                Console.WriteLine(
                    "RESULT: INDETERMINATE. No ACL conclusion.");
            }

            Console.WriteLine("Workspace preserved: " + workspace);

            testSucceeded =
                (moveSucceeded || accessDenied) && !renameIndeterminate;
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

            string childRestorePath =
                Directory.Exists(moved) ? moved : original;

            if (childAclCaptured && childAclChanged &&
                originalChildDacl is not null)
            {
                try
                {
                    if (!Directory.Exists(childRestorePath))
                        throw new DirectoryNotFoundException(
                            "Child directory object not found at either expected path.");

                    DirectorySecurity restoreChildAcl = new();

                    restoreChildAcl.SetSecurityDescriptorSddlForm(
                        originalChildDacl,
                        AccessControlSections.Access);

                    new DirectoryInfo(childRestorePath)
                        .SetAccessControl(restoreChildAcl);

                    DirectorySecurity restoredChildAcl =
                        new DirectoryInfo(childRestorePath).GetAccessControl();

                    string actualChildDacl =
                        restoredChildAcl.GetSecurityDescriptorSddlForm(
                            AccessControlSections.Access);

                    Console.WriteLine(
                        "Expected child DACL: " + originalChildDacl);
                    Console.WriteLine(
                        "Actual child DACL:   " + actualChildDacl);

                    if (!String.Equals(
                        originalChildDacl,
                        actualChildDacl,
                        StringComparison.Ordinal))
                    {
                        throw new InvalidOperationException(
                            "Child DACL differs from captured original DACL.");
                    }

                    childRestoreSucceeded = true;
                    Console.WriteLine("CHILD DACL RESTORE: VERIFIED");
                }
                catch (Exception ex)
                {
                    Console.WriteLine("CHILD ACL RESTORE: FAILED");
                    Console.WriteLine(ex);
                }
            }
            else if (childAclCaptured && !childAclChanged)
            {
                childRestoreSucceeded = true;
                Console.WriteLine("CHILD ACL RESTORE: NOT NEEDED");
            }

            if (parentAclCaptured && parentAclChanged &&
                originalParentDacl is not null)
            {
                try
                {
                    DirectorySecurity restoreParentAcl = new();

                    restoreParentAcl.SetSecurityDescriptorSddlForm(
                        originalParentDacl,
                        AccessControlSections.Access);

                    new DirectoryInfo(parent)
                        .SetAccessControl(restoreParentAcl);

                    DirectorySecurity restoredParentAcl =
                        new DirectoryInfo(parent).GetAccessControl();

                    string actualParentDacl =
                        restoredParentAcl.GetSecurityDescriptorSddlForm(
                            AccessControlSections.Access);

                    Console.WriteLine(
                        "Expected parent DACL: " + originalParentDacl);
                    Console.WriteLine(
                        "Actual parent DACL:   " + actualParentDacl);

                    if (!String.Equals(
                        originalParentDacl,
                        actualParentDacl,
                        StringComparison.Ordinal))
                    {
                        throw new InvalidOperationException(
                            "Parent DACL differs from captured original DACL.");
                    }

                    parentRestoreSucceeded = true;
                    Console.WriteLine("PARENT DACL RESTORE: VERIFIED");
                }
                catch (Exception ex)
                {
                    Console.WriteLine("PARENT ACL RESTORE: FAILED");
                    Console.WriteLine(ex);
                }
            }
            else if (parentAclCaptured && !parentAclChanged)
            {
                parentRestoreSucceeded = true;
                Console.WriteLine("PARENT ACL RESTORE: NOT NEEDED");
            }
        }

        bool restoreSucceeded =
            parentRestoreSucceeded && childRestoreSucceeded;

        if (!restoreSucceeded)
        {
            Console.WriteLine(
                "CRITICAL WARNING: Both ACL restorations were not confirmed.");
            return 2;
        }

        Console.WriteLine("BOTH DACL RESTORATIONS VERIFIED.");

        return testSucceeded ? 0 : 1;
    }
}