using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Runtime.InteropServices;

class Program
{
    const uint DELETE_ACCESS = 0x00010000;
    const uint FILE_READ_ATTRIBUTES = 0x80;
    const uint SYNCHRONIZE = 0x100000;
    const uint FILE_SHARE_ALL = 7;
    const uint OPEN_EXISTING = 3;
    const uint FILE_FLAG_BACKUP_SEMANTICS = 0x02000000;
    const int FILE_RENAME_INFO = 3;

    static readonly IntPtr INVALID_HANDLE_VALUE = new(-1);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateFileW(
        string name, uint access, uint share, IntPtr security,
        uint disposition, uint flags, IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool SetFileInformationByHandle(
        IntPtr handle, int infoClass, IntPtr info, uint size);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool CloseHandle(IntPtr handle);

    static void Main()
    {
        string root = Path.Combine(
            AppContext.BaseDirectory,
            "RenameProbe_" + Guid.NewGuid().ToString("N"));

        string source = Path.Combine(root, "Original");
        string target = Path.Combine(root, "MovedOriginal_Тест_2026");

        Directory.CreateDirectory(source);

        Console.WriteLine("=== ISOLATED NATIVE RENAME TEST ===");
        Console.WriteLine("Architecture: " + RuntimeInformation.ProcessArchitecture);
        Console.WriteLine("Workspace: " + root);
        Console.WriteLine("Source: " + source);
        Console.WriteLine("Target: " + target);

        IntPtr handle = CreateFileW(
            source,
            FILE_READ_ATTRIBUTES | DELETE_ACCESS | SYNCHRONIZE,
            FILE_SHARE_ALL,
            IntPtr.Zero,
            OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS,
            IntPtr.Zero);

        if (handle == INVALID_HANDLE_VALUE)
        {
            Console.WriteLine("CREATE HANDLE FAILED: " + Marshal.GetLastWin32Error());
            return;
        }

        try
        {
            byte[] nameBytes = Encoding.Unicode.GetBytes(target);

            int rootOffset = IntPtr.Size == 8 ? 8 : 4;
            int lengthOffset = rootOffset + IntPtr.Size;
            int nameOffset = lengthOffset + sizeof(uint);
            int bufferSize = nameOffset + nameBytes.Length;

            IntPtr buffer = Marshal.AllocHGlobal(bufferSize);

            try
            {
                Marshal.Copy(new byte[bufferSize], 0, buffer, bufferSize);
                Marshal.WriteByte(buffer, 0, 0);
                Marshal.WriteIntPtr(buffer, rootOffset, IntPtr.Zero);
                Marshal.WriteInt32(buffer, lengthOffset, nameBytes.Length);
                Marshal.Copy(nameBytes, 0, IntPtr.Add(buffer, nameOffset), nameBytes.Length);

                Console.WriteLine();
                Console.WriteLine("=== BUFFER ===");
                Console.WriteLine("Name byte length: " + nameBytes.Length);
                Console.WriteLine("Buffer size: " + bufferSize);
                Console.WriteLine("Name bytes: " + BitConverter.ToString(nameBytes));
                Console.WriteLine("UTF-16 units: " +
                    string.Join(" ", target.Select(c => ((int)c).ToString("X4"))));

                bool ok = SetFileInformationByHandle(
                    handle, FILE_RENAME_INFO, buffer, (uint)bufferSize);

                int error = ok ? 0 : Marshal.GetLastWin32Error();

                Console.WriteLine();
                Console.WriteLine("=== API RESULT ===");
                Console.WriteLine("Rename returned: " + ok);
                Console.WriteLine("Last error: " + error);
            }
            finally
            {
                Marshal.FreeHGlobal(buffer);
            }
        }
        finally
        {
            CloseHandle(handle);
        }

        Console.WriteLine();
        Console.WriteLine("=== ACTUAL DISK STATE ===");
        Console.WriteLine("Source exists: " + Directory.Exists(source));
        Console.WriteLine("Target exists: " + Directory.Exists(target));

        foreach (string path in Directory.GetDirectories(root))
        {
            string name = Path.GetFileName(path);
            Console.WriteLine("Actual name: [" + name + "]");
            Console.WriteLine("Actual UTF-16 units: " +
                string.Join(" ", name.Select(c => ((int)c).ToString("X4"))));
        }

        Console.WriteLine();
        Console.WriteLine("Workspace preserved: " + root);
    }
}
