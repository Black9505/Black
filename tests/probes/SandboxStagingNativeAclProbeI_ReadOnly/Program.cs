using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;

internal static class Program
{
    private const uint FILE_READ_ATTRIBUTES = 0x80;
    private const uint FILE_SHARE_ALL = 7;
    private const uint OPEN_EXISTING = 3;
    private const uint FILE_FLAG_BACKUP_SEMANTICS = 0x02000000;
    private const int FileIdInfo = 18;

    [StructLayout(LayoutKind.Sequential)]
    private struct FILETIME
    {
        public uint Low;
        public uint High;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct BY_HANDLE_FILE_INFORMATION
    {
        public uint FileAttributes;
        public FILETIME CreationTime;
        public FILETIME LastAccessTime;
        public FILETIME LastWriteTime;
        public uint VolumeSerialNumber;
        public uint FileSizeHigh;
        public uint FileSizeLow;
        public uint NumberOfLinks;
        public uint FileIndexHigh;
        public uint FileIndexLow;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct FILE_ID_128
    {
        public ulong Low;
        public ulong High;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct FILE_ID_INFO
    {
        public ulong VolumeSerialNumber;
        public FILE_ID_128 FileId;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct FILE_RENAME_INFO_LAYOUT
    {
        [MarshalAs(UnmanagedType.U1)]
        public bool ReplaceIfExists;

        public IntPtr RootDirectory;
        public uint FileNameLength;
        public char FileName;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(
        string name, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr handle);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandle(
        IntPtr handle, out BY_HANDLE_FILE_INFORMATION information);

    [DllImport("kernel32.dll", EntryPoint = "GetFileInformationByHandleEx",
        SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetFileInformationByHandleEx_FileIdInfo(
        IntPtr handle, int informationClass,
        out FILE_ID_INFO information, uint bufferSize);

    [DllImport("kernel32.dll", EntryPoint = "GetFinalPathNameByHandleW",
        CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandleW(
        IntPtr handle, StringBuilder path, uint length, uint flags);

    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException("FAIL: " + message);

        Console.WriteLine("PASS: " + message);
    }

    private static int Main()
    {
        if (!OperatingSystem.IsWindows())
            throw new PlatformNotSupportedException();

        Console.WriteLine("=== READ-ONLY WINDOWS API PROBE ===");
        Console.WriteLine("Architecture: " +
            RuntimeInformation.ProcessArchitecture);
        Console.WriteLine("Pointer size: " + IntPtr.Size);

        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "ReadOnlyWorkspace_" + Guid.NewGuid().ToString("N"));

        string directory = Path.Combine(workspace, "IdentityTarget");

        IntPtr handle = new IntPtr(-1);

        try
        {
            Directory.CreateDirectory(directory);

            Console.WriteLine("Workspace: " + workspace);

            handle = CreateFileW(
                directory,
                FILE_READ_ATTRIBUTES,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                FILE_FLAG_BACKUP_SEMANTICS,
                IntPtr.Zero);

            Check(handle != new IntPtr(-1),
                "directory handle opened for read-only attributes");

            Check(GetFileInformationByHandle(
                handle, out BY_HANDLE_FILE_INFORMATION basicInfo),
                "GetFileInformationByHandle succeeded");

            Console.WriteLine(
                "Volume serial: " + basicInfo.VolumeSerialNumber.ToString("X8"));

            Console.WriteLine(
                "File index: " +
                basicInfo.FileIndexHigh.ToString("X8") +
                basicInfo.FileIndexLow.ToString("X8"));

            uint idInfoSize = (uint)Marshal.SizeOf<FILE_ID_INFO>();

            Check(GetFileInformationByHandleEx_FileIdInfo(
                handle, FileIdInfo, out FILE_ID_INFO idInfo, idInfoSize),
                "GetFileInformationByHandleEx(FileIdInfo) succeeded");

            Console.WriteLine(
                "FILE_ID_INFO size: " + idInfoSize);

            Console.WriteLine(
                "Volume serial (64-bit): " +
                idInfo.VolumeSerialNumber.ToString("X16"));

            Console.WriteLine(
                "File ID: " +
                idInfo.FileId.High.ToString("X16") +
                idInfo.FileId.Low.ToString("X16"));

            var finalPath = new StringBuilder(32768);

            uint pathLength = GetFinalPathNameByHandleW(
                handle, finalPath, (uint)finalPath.Capacity, 0);

            Check(pathLength > 0 && pathLength < finalPath.Capacity,
                "GetFinalPathNameByHandleW succeeded");

            Console.WriteLine("Final path: " + finalPath);

            Console.WriteLine("\n=== FILE_RENAME_INFO ABI LAYOUT ===");

            int replaceOffset = (int)Marshal.OffsetOf<
                FILE_RENAME_INFO_LAYOUT>(
                    nameof(FILE_RENAME_INFO_LAYOUT.ReplaceIfExists));

            int rootOffset = (int)Marshal.OffsetOf<
                FILE_RENAME_INFO_LAYOUT>(
                    nameof(FILE_RENAME_INFO_LAYOUT.RootDirectory));

            int lengthOffset = (int)Marshal.OffsetOf<
                FILE_RENAME_INFO_LAYOUT>(
                    nameof(FILE_RENAME_INFO_LAYOUT.FileNameLength));

            int nameOffset = (int)Marshal.OffsetOf<
                FILE_RENAME_INFO_LAYOUT>(
                    nameof(FILE_RENAME_INFO_LAYOUT.FileName));

            int structureSize =
                Marshal.SizeOf<FILE_RENAME_INFO_LAYOUT>();

            Console.WriteLine("Structure size: " + structureSize);
            Console.WriteLine("ReplaceIfExists offset: " + replaceOffset);
            Console.WriteLine("RootDirectory offset: " + rootOffset);
            Console.WriteLine("FileNameLength offset: " + lengthOffset);
            Console.WriteLine("FileName offset: " + nameOffset);

            int expectedRoot = IntPtr.Size == 8 ? 8 : 4;
            int expectedLength = expectedRoot + IntPtr.Size;
            int expectedName = expectedLength + 4;

            Check(replaceOffset == 0,
                "ReplaceIfExists offset matches expected ABI");

            Check(rootOffset == expectedRoot,
                "RootDirectory offset matches expected ABI");

            Check(lengthOffset == expectedLength,
                "FileNameLength offset matches expected ABI");

            Check(nameOffset == expectedName,
                "FileName offset matches expected ABI");

            Console.WriteLine("\nREAD-ONLY PROBE PASSED.");
            Console.WriteLine("No ACL changes or rename operations were performed.");
            Console.WriteLine("Workspace preserved: " + workspace);

            return 0;
        }
        catch (Exception ex)
        {
            Console.WriteLine("\nPROBE FAILED:");
            Console.WriteLine(ex);
            Console.WriteLine("Workspace preserved: " + workspace);
            return 1;
        }
        finally
        {
            if (handle != new IntPtr(-1))
                CloseHandle(handle);
        }
    }
}