using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Runtime.InteropServices;

class Program
{
    const uint DELETE_ACCESS = 0x10000;
    const uint FILE_READ_ATTRIBUTES = 0x80;
    const uint SYNCHRONIZE = 0x100000;
    const uint SHARE_ALL = 7;
    const uint OPEN_EXISTING = 3;
    const uint BACKUP_SEMANTICS = 0x02000000;
    const int FILE_RENAME_INFO = 3;

    static readonly IntPtr INVALID = new(-1);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateFileW(string name, uint access, uint share,
        IntPtr security, uint disposition, uint flags, IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetFileInformationByHandle(
        IntPtr handle, int infoClass, IntPtr info, uint size);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);

    static void Main()
    {
        string root = Path.Combine(AppContext.BaseDirectory,
            "TopologyProbe_" + Guid.NewGuid().ToString("N"));

        string parent = Path.Combine(root, "GuardedParent");
        string source = Path.Combine(parent, "Original");
        string target = Path.Combine(root, "MovedOriginal");

        Directory.CreateDirectory(source);

        Console.WriteLine("=== MATCHING H DIRECTORY TOPOLOGY ===");
        Console.WriteLine("Workspace: " + root);
        Console.WriteLine("Source: " + source);
        Console.WriteLine("Target: " + target);

        IntPtr handle = CreateFileW(source,
            FILE_READ_ATTRIBUTES | DELETE_ACCESS | SYNCHRONIZE,
            SHARE_ALL, IntPtr.Zero, OPEN_EXISTING,
            BACKUP_SEMANTICS, IntPtr.Zero);

        if (handle == INVALID)
        {
            Console.WriteLine("OPEN FAILED: " + Marshal.GetLastWin32Error());
            return;
        }

        try
        {
            byte[] bytes = Encoding.Unicode.GetBytes(target);
            int rootOffset = IntPtr.Size == 8 ? 8 : 4;
            int lengthOffset = rootOffset + IntPtr.Size;
            int nameOffset = lengthOffset + 4;
            int size = nameOffset + bytes.Length + 2;

            IntPtr buffer = Marshal.AllocHGlobal(size);
            try
            {
                Marshal.Copy(new byte[size], 0, buffer, size);
                Marshal.WriteByte(buffer, 0, 0);
                Marshal.WriteIntPtr(buffer, rootOffset, IntPtr.Zero);
                Marshal.WriteInt32(buffer, lengthOffset, bytes.Length);
                Marshal.Copy(bytes, 0, IntPtr.Add(buffer, nameOffset), bytes.Length);

                Console.WriteLine("Name byte length: " + bytes.Length);
                Console.WriteLine("Buffer size: " + size);
                Console.WriteLine("Name bytes: " + BitConverter.ToString(bytes));

                bool ok = SetFileInformationByHandle(
                    handle, FILE_RENAME_INFO, buffer, (uint)size);

                Console.WriteLine("Rename returned: " + ok);
                Console.WriteLine("Last error: " +
                    (ok ? 0 : Marshal.GetLastWin32Error()));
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

        Console.WriteLine("Source exists: " + Directory.Exists(source));
        Console.WriteLine("Target exists: " + Directory.Exists(target));

        foreach (string path in Directory.GetDirectories(root, "*",
                     SearchOption.AllDirectories))
        {
            Console.WriteLine("Actual directory: " + path);
            Console.WriteLine("Name UTF-16: " +
                string.Join(" ", Path.GetFileName(path)
                    .Select(c => ((int)c).ToString("X4"))));
        }

        Console.WriteLine("Workspace preserved: " + root);
    }
}

