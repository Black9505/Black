using System;
using System.IO;
using System.Runtime.InteropServices;

[StructLayout(LayoutKind.Sequential)]
internal struct UnicodeString
{
    public ushort Length;
    public ushort MaximumLength;
    public IntPtr Buffer;
}

[StructLayout(LayoutKind.Sequential)]
internal struct ObjectAttributes
{
    public uint Length;
    public IntPtr RootDirectory;
    public IntPtr ObjectName;
    public uint Attributes;
    public IntPtr SecurityDescriptor;
    public IntPtr SecurityQualityOfService;
}

[StructLayout(LayoutKind.Sequential)]
internal struct IoStatusBlock
{
    public IntPtr StatusOrPointer;
    public UIntPtr Information;
}

internal static class Program
{
    private const uint FileAddSubdirectory = 0x0004;
    private const uint FileListDirectory = 0x0001;
    private const uint FileReadAttributes = 0x0080;
    private const uint Synchronize = 0x00100000;

    private const uint FileAttributeDirectory = 0x0010;
    private const uint FileShareAll = 0x0007;

    private const uint FileCreate = 2;
    private const uint FileOpen = 1;
    private const uint FileDirectoryFile = 0x0001;

    private const uint ObjCaseInsensitive = 0x0040;

    private const uint FileCreated = 2;
    private const uint FileOpened = 1;

    private const uint StatusObjectNameCollision = 0xC0000035;

    [DllImport("ntdll.dll", ExactSpelling = true)]
    private static extern int NtCreateFile(
        out IntPtr fileHandle,
        uint desiredAccess,
        ref ObjectAttributes objectAttributes,
        out IoStatusBlock ioStatusBlock,
        IntPtr allocationSize,
        uint fileAttributes,
        uint shareAccess,
        uint createDisposition,
        uint createOptions,
        IntPtr eaBuffer,
        uint eaLength);

    [DllImport("kernel32.dll", ExactSpelling = true, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr handle);

    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException("FAIL: " + message);
    }

    private static uint IosbStatus(IoStatusBlock io)
    {
        return unchecked((uint)io.StatusOrPointer.ToInt64());
    }

    private static void PrintIo(string label, int status, IoStatusBlock io)
    {
        Console.WriteLine(
            $"{label}: NTSTATUS=0x{unchecked((uint)status):X8}, " +
            $"IOSB.Status=0x{IosbStatus(io):X8}, " +
            $"IOSB.Information={io.Information.ToUInt64()}");
    }

    private static int OpenNt(
        string name,
        IntPtr rootDirectory,
        uint desiredAccess,
        uint disposition,
        uint options,
        out IntPtr handle,
        out IoStatusBlock io)
    {
        IntPtr nameBuffer = IntPtr.Zero;
        IntPtr unicodeBuffer = IntPtr.Zero;

        try
        {
            nameBuffer = Marshal.StringToHGlobalUni(name);

            var unicodeName = new UnicodeString
            {
                Length = checked((ushort)(name.Length * 2)),
                MaximumLength = checked((ushort)((name.Length + 1) * 2)),
                Buffer = nameBuffer
            };

            unicodeBuffer = Marshal.AllocHGlobal(
                Marshal.SizeOf<UnicodeString>());

            Marshal.StructureToPtr(
                unicodeName,
                unicodeBuffer,
                false);

            var attributes = new ObjectAttributes
            {
                Length = (uint)Marshal.SizeOf<ObjectAttributes>(),
                RootDirectory = rootDirectory,
                ObjectName = unicodeBuffer,
                Attributes = ObjCaseInsensitive,
                SecurityDescriptor = IntPtr.Zero,
                SecurityQualityOfService = IntPtr.Zero
            };

            return NtCreateFile(
                out handle,
                desiredAccess,
                ref attributes,
                out io,
                IntPtr.Zero,
                FileAttributeDirectory,
                FileShareAll,
                disposition,
                options,
                IntPtr.Zero,
                0);
        }
        finally
        {
            if (unicodeBuffer != IntPtr.Zero)
                Marshal.FreeHGlobal(unicodeBuffer);

            if (nameBuffer != IntPtr.Zero)
                Marshal.FreeHGlobal(nameBuffer);
        }
    }

    private static void CloseIfValid(IntPtr handle)
    {
        if (handle != IntPtr.Zero && handle != new IntPtr(-1))
        {
            if (!CloseHandle(handle))
            {
                Console.WriteLine(
                    $"WARNING: CloseHandle failed: {Marshal.GetLastWin32Error()}");
            }
        }
    }

    private static void Main()
    {
        Check(OperatingSystem.IsWindows(), "Windows required.");
        Check(IntPtr.Size == 8, "64-bit process required.");

        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "NtCreateFileWorkspace_" + Guid.NewGuid().ToString("N"));

        Directory.CreateDirectory(workspace);

        string childName = "child_" + Guid.NewGuid().ToString("N");
        string expectedChild = Path.Combine(workspace, childName);

        Check(!Directory.Exists(expectedChild),
            "Unique child unexpectedly exists before test.");

        string absoluteNtPath = @"\??\" + Path.GetFullPath(workspace);

        IntPtr rootHandle = IntPtr.Zero;
        IntPtr childHandle = IntPtr.Zero;
        IntPtr reopenedHandle = IntPtr.Zero;

        try
        {
            Console.WriteLine("=== NTCREATEFILE RUNTIME PROBE V2 ===");
            Console.WriteLine($"Workspace: {workspace}");
            Console.WriteLine($"Child name: {childName}");
            Console.WriteLine($"Architecture: {RuntimeInformation.ProcessArchitecture}");
            Console.WriteLine($"Pointer size: {IntPtr.Size}");

            uint childAccess =
                FileListDirectory |
                FileReadAttributes |
                Synchronize;

            uint parentAccess =
                childAccess |
                FileAddSubdirectory;

            Console.WriteLine();
            Console.WriteLine("1. Open parent directory by NtCreateFile");

            int status = OpenNt(
                absoluteNtPath,
                IntPtr.Zero,
                parentAccess,
                FileOpen,
                FileDirectoryFile,
                out rootHandle,
                out IoStatusBlock rootIo);

            PrintIo("Parent open", status, rootIo);

            Check(status >= 0,
                $"Parent open failed: 0x{unchecked((uint)status):X8}");

            Check(rootHandle != IntPtr.Zero,
                "Parent handle is null.");

            Check(rootIo.Information.ToUInt64() == FileOpened,
                $"Expected FILE_OPENED, got {rootIo.Information}");

            Console.WriteLine("PASS: parent directory opened with add-subdirectory access");

            Console.WriteLine();
            Console.WriteLine("2. Create a unique child relative to RootDirectory");

            status = OpenNt(
                childName,
                rootHandle,
                childAccess,
                FileCreate,
                FileDirectoryFile,
                out childHandle,
                out IoStatusBlock createIo);

            PrintIo("Relative create", status, createIo);

            Check(status >= 0,
                $"Relative create failed: 0x{unchecked((uint)status):X8}");

            Check(childHandle != IntPtr.Zero,
                "Created child handle is null.");

            Check(createIo.Information.ToUInt64() == FileCreated,
                $"Expected FILE_CREATED, got {createIo.Information}");

            Check(Directory.Exists(expectedChild),
                "Created directory is not visible in filesystem.");

            Console.WriteLine("PASS: child created relative to parent handle");

            Console.WriteLine();
            Console.WriteLine("3. Reopen the same child relative to RootDirectory");

            status = OpenNt(
                childName,
                rootHandle,
                childAccess,
                FileOpen,
                FileDirectoryFile,
                out reopenedHandle,
                out IoStatusBlock reopenIo);

            PrintIo("Relative reopen", status, reopenIo);

            Check(status >= 0,
                $"Relative reopen failed: 0x{unchecked((uint)status):X8}");

            Check(reopenedHandle != IntPtr.Zero,
                "Reopened child handle is null.");

            Check(reopenIo.Information.ToUInt64() == FileOpened,
                $"Expected FILE_OPENED, got {reopenIo.Information}");

            Console.WriteLine("PASS: relative child reopen");

            Console.WriteLine();
            Console.WriteLine("4. Verify duplicate FILE_CREATE is rejected");

            status = OpenNt(
                childName,
                rootHandle,
                childAccess,
                FileCreate,
                FileDirectoryFile,
                out IntPtr duplicateHandle,
                out IoStatusBlock duplicateIo);

            PrintIo("Duplicate create", status, duplicateIo);

            CloseIfValid(duplicateHandle);

            Check(
                unchecked((uint)status) == StatusObjectNameCollision,
                $"Expected STATUS_OBJECT_NAME_COLLISION, got 0x{unchecked((uint)status):X8}");

            Console.WriteLine("PASS: duplicate creation rejected");

            Console.WriteLine();
            Console.WriteLine("ALL 4 NTCREATEFILE RUNTIME CHECKS PASSED");
            Console.WriteLine("Workspace and child directory were preserved.");
        }
        finally
        {
            CloseIfValid(reopenedHandle);
            CloseIfValid(childHandle);
            CloseIfValid(rootHandle);
        }
    }
}