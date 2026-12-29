using System;
using System.IO;
using System.Runtime.InteropServices;

internal static class Program
{
    private const uint FILE_READ_ATTRIBUTES = 0x00000080;
    private const uint FILE_ADD_FILE = 0x00000002;
    private const uint SYNCHRONIZE = 0x00100000;

    private const uint FILE_SHARE_ALL = 0x00000007;
    private const uint OPEN_EXISTING = 3;
    private const uint FILE_FLAG_BACKUP_SEMANTICS = 0x02000000;

    private const uint FILE_CREATE = 2;
    private const uint FILE_NON_DIRECTORY_FILE = 0x00000040;
    private const uint FILE_SYNCHRONOUS_IO_NONALERT = 0x00000020;
    private const uint OBJ_CASE_INSENSITIVE = 0x00000040;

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
        string fileName,
        uint desiredAccess,
        uint shareMode,
        IntPtr securityAttributes,
        uint creationDisposition,
        uint flagsAndAttributes,
        IntPtr templateFile
    );

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);

    [DllImport("ntdll.dll")]
    private static extern int NtCreateFile(
        out IntPtr fileHandle,
        uint desiredAccess,
        ref OBJECT_ATTRIBUTES objectAttributes,
        out IO_STATUS_BLOCK ioStatusBlock,
        IntPtr allocationSize,
        uint fileAttributes,
        uint shareAccess,
        uint createDisposition,
        uint createOptions,
        IntPtr eaBuffer,
        uint eaLength
    );

    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new Exception(message);

        Console.WriteLine("PASS: " + message);
    }

    private static void CreateRelativeFile(IntPtr directoryHandle, string name)
    {
        IntPtr nameBuffer = Marshal.StringToHGlobalUni(name);

        try
        {
            var unicodeName = new UNICODE_STRING
            {
                Length = checked((ushort)(name.Length * 2)),
                MaximumLength = checked((ushort)(name.Length * 2 + 2)),
                Buffer = nameBuffer
            };

            IntPtr unicodePointer = Marshal.AllocHGlobal(
                Marshal.SizeOf<UNICODE_STRING>()
            );

            try
            {
                Marshal.StructureToPtr(unicodeName, unicodePointer, false);

                var attributes = new OBJECT_ATTRIBUTES
                {
                    Length = Marshal.SizeOf<OBJECT_ATTRIBUTES>(),
                    RootDirectory = directoryHandle,
                    ObjectName = unicodePointer,
                    Attributes = OBJ_CASE_INSENSITIVE
                };

                int status = NtCreateFile(
                    out IntPtr fileHandle,
                    FILE_READ_ATTRIBUTES | 0x00000002 | SYNCHRONIZE,
                    ref attributes,
                    out IO_STATUS_BLOCK ioStatus,
                    IntPtr.Zero,
                    0x80,
                    FILE_SHARE_ALL,
                    FILE_CREATE,
                    FILE_NON_DIRECTORY_FILE | FILE_SYNCHRONOUS_IO_NONALERT,
                    IntPtr.Zero,
                    0
                );

                Console.WriteLine(
                    $"NtCreateFile status: 0x{unchecked((uint)status):X8}"
                );

                Check(status == 0, "relative file creation returned STATUS_SUCCESS");

                Check(
                    fileHandle != IntPtr.Zero &&
                    fileHandle != INVALID_HANDLE_VALUE,
                    "file handle is valid"
                );

                CloseHandle(fileHandle);
            }
            finally
            {
                Marshal.FreeHGlobal(unicodePointer);
            }
        }
        finally
        {
            Marshal.FreeHGlobal(nameBuffer);
        }
    }

    private static int Main()
    {
        Console.WriteLine("=== DIRECTORY MOVE / HANDLE PROBE ===");
        Console.WriteLine("Architecture: " + RuntimeInformation.ProcessArchitecture);

        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "MoveWorkspace_" + Guid.NewGuid().ToString("N")
        );

        string trustedRoot = Path.Combine(workspace, "TrustedRoot");
        string outsideRoot = Path.Combine(workspace, "OutsideRoot");

        string original = Path.Combine(trustedRoot, "Original");
        string moved = Path.Combine(outsideRoot, "MovedOriginal");
        string marker = "created_through_preserved_handle.txt";

        IntPtr directoryHandle = INVALID_HANDLE_VALUE;

        try
        {
            Directory.CreateDirectory(original);
            Directory.CreateDirectory(outsideRoot);

            Console.WriteLine("Workspace: " + workspace);

            Console.WriteLine("\n=== TEST C1: OPEN ORIGINAL DIRECTORY ===");

            directoryHandle = CreateFileW(
                original,
                FILE_READ_ATTRIBUTES | FILE_ADD_FILE | SYNCHRONIZE,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS,
                IntPtr.Zero
            );

            Check(
                directoryHandle != INVALID_HANDLE_VALUE,
                "original directory opened with delete sharing"
            );

            Console.WriteLine("\n=== TEST C2: MOVE OPEN DIRECTORY ===");

            Directory.Move(original, moved);

            Check(
                Directory.Exists(moved),
                "original directory moved outside trusted root"
            );

            Directory.CreateDirectory(original);

            Check(
                Directory.Exists(original),
                "replacement directory created at original path"
            );

            Console.WriteLine("\n=== TEST C3: CREATE THROUGH OLD HANDLE ===");

            CreateRelativeFile(directoryHandle, marker);

            string movedMarker = Path.Combine(moved, marker);
            string replacementMarker = Path.Combine(original, marker);

            Check(
                File.Exists(movedMarker),
                "marker exists in moved original directory"
            );

            Check(
                !File.Exists(replacementMarker),
                "marker does not exist in replacement directory"
            );

            Console.WriteLine("\n=== SECURITY INTERPRETATION ===");
            Console.WriteLine("The handle retained the original directory identity.");
            Console.WriteLine("The original directory was moved outside TrustedRoot.");
            Console.WriteLine("A handle-relative write still reached that directory.");

            Console.WriteLine("\nWorkspace preserved: " + workspace);
            Console.WriteLine("No cleanup performed.");

            return 0;
        }
        catch (Exception ex)
        {
            Console.WriteLine("\nTEST ERROR: " + ex);
            Console.WriteLine("Workspace preserved: " + workspace);
            return 1;
        }
        finally
        {
            if (directoryHandle != INVALID_HANDLE_VALUE)
                CloseHandle(directoryHandle);
        }
    }
}
