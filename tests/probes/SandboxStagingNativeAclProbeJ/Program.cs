using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

internal static class Program
{
    private const uint DELETE = 0x00010000;
    private const uint FILE_READ_ATTRIBUTES = 0x80;
    private const uint SYNCHRONIZE = 0x100000;
    private const uint SHARE_ALL = 7;
    private const uint OPEN_EXISTING = 3;
    private const uint BACKUP_SEMANTICS = 0x02000000;
    private const int FileRenameInfo = 3;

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

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(
        string name, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetFileInformationByHandle(
        IntPtr hFile, int fileInformationClass,
        IntPtr buffer, uint bufferSize);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetFileInformationByHandle(
        IntPtr hFile, out BY_HANDLE_FILE_INFORMATION info);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);

    private static readonly IntPtr InvalidHandle = new(-1);

    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new Exception("FAIL: " + message);

        Console.WriteLine("PASS: " + message);
    }

    private static string Identity(BY_HANDLE_FILE_INFORMATION i) =>
        $"{i.VolumeSerialNumber:X8}:{i.FileIndexHigh:X8}{i.FileIndexLow:X8}";

    public static int Main()
    {
        IntPtr sourceHandle = InvalidHandle;
        IntPtr targetHandle = InvalidHandle;

        try
        {
            Console.WriteLine("=== TEST J: ISOLATED FILE_RENAME_INFO PROBE ===");
            Console.WriteLine("Architecture: " + RuntimeInformation.ProcessArchitecture);
            Console.WriteLine("Pointer size: " + IntPtr.Size);

            string workspace = Path.Combine(
                AppContext.BaseDirectory,
                "RenameWorkspaceJ_" + Guid.NewGuid().ToString("N"));

            string original = Path.Combine(workspace, "Original");
            string target = Path.Combine(workspace, "MovedOriginal");

            Directory.CreateDirectory(original);

            Console.WriteLine("Workspace: " + workspace);
            Console.WriteLine("Original:  " + original);
            Console.WriteLine("Target:    " + target);

            sourceHandle = CreateFileW(
                original,
                DELETE | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                BACKUP_SEMANTICS,
                IntPtr.Zero);

            Check(sourceHandle != InvalidHandle, "Open original directory handle");

            Check(
                GetFileInformationByHandle(sourceHandle, out var before),
                "Read source identity before rename");

            Console.WriteLine("Identity before: " + Identity(before));

            byte[] nameBytes = Encoding.Unicode.GetBytes(target);

            int rootOffset = IntPtr.Size == 8 ? 8 : 4;
            int lengthOffset = rootOffset + IntPtr.Size;
            int nameOffset = lengthOffset + sizeof(uint);
            int bufferSize = checked(nameOffset + nameBytes.Length);

            Console.WriteLine("FileName offset: " + nameOffset);
            Console.WriteLine("FileNameLength: " + nameBytes.Length);
            Console.WriteLine("Buffer size: " + bufferSize);
            Console.WriteLine("Marshal.SizeOf is intentionally not used as the filename offset.");

            Check(nameBytes.Length == target.Length * 2, "UTF-16 byte length");
            Check(bufferSize == nameOffset + nameBytes.Length, "Variable-length buffer size");

            IntPtr buffer = Marshal.AllocHGlobal(bufferSize);

            try
            {
                byte[] zero = new byte[bufferSize];
                Marshal.Copy(zero, 0, buffer, bufferSize);

                Marshal.WriteByte(buffer, 0, 0);
                Marshal.WriteIntPtr(buffer, rootOffset, IntPtr.Zero);
                Marshal.WriteInt32(buffer, lengthOffset, nameBytes.Length);

                Marshal.Copy(
                    nameBytes, 0, IntPtr.Add(buffer, nameOffset), nameBytes.Length);

                byte[] readBack = new byte[nameBytes.Length];
                Marshal.Copy(
                    IntPtr.Add(buffer, nameOffset), readBack, 0, readBack.Length);

                Check(
                    Convert.ToHexString(readBack) == Convert.ToHexString(nameBytes),
                    "Buffer filename bytes exactly match source UTF-16 bytes");

                Console.WriteLine("Filename UTF-16 units:");
                for (int i = 0; i < target.Length; i++)
                    Console.Write($"U+{(ushort)target[i]:X4} ");
                Console.WriteLine();

                bool renamed = SetFileInformationByHandle(
                    sourceHandle,
                    FileRenameInfo,
                    buffer,
                    checked((uint)bufferSize));

                if (!renamed)
                {
                    int error = Marshal.GetLastWin32Error();
                    throw new IOException(
                        $"SetFileInformationByHandle failed. Win32 error: {error}");
                }

                Console.WriteLine("SetFileInformationByHandle returned TRUE.");
            }
            finally
            {
                Marshal.FreeHGlobal(buffer);
            }

            Check(!Directory.Exists(original), "Original path no longer exists");
            Check(Directory.Exists(target), "Target path exists");

            targetHandle = CreateFileW(
                target,
                FILE_READ_ATTRIBUTES,
                SHARE_ALL,
                IntPtr.Zero,
                OPEN_EXISTING,
                BACKUP_SEMANTICS,
                IntPtr.Zero);

            Check(targetHandle != InvalidHandle, "Open renamed directory");

            Check(
                GetFileInformationByHandle(targetHandle, out var after),
                "Read target identity after rename");

            Console.WriteLine("Identity after:  " + Identity(after));

            Check(
                Identity(before) == Identity(after),
                "Object identity unchanged across rename");

            Console.WriteLine("RESULT: TEST J PASSED");
            Console.WriteLine("Preserved workspace: " + workspace);
            return 0;
        }
        catch (Exception ex)
        {
            Console.WriteLine("RESULT: TEST J FAILED");
            Console.WriteLine(ex);
            return 2;
        }
        finally
        {
            if (targetHandle != InvalidHandle)
                CloseHandle(targetHandle);

            if (sourceHandle != InvalidHandle)
                CloseHandle(sourceHandle);
        }
    }
}
