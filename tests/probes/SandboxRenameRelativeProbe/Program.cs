using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Runtime.InteropServices;

class Program
{
    const uint DELETE_ACCESS = 0x10000;
    const uint FILE_READ_ATTRIBUTES = 0x80;
    const uint FILE_ADD_FILE = 0x2;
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
            "RelativeProbe_" + Guid.NewGuid().ToString("N"));
        string parent = Path.Combine(root, "GuardedParent");
        string source = Path.Combine(parent, "Original");
        string target = Path.Combine(root, "MovedOriginal");

        Directory.CreateDirectory(source);

        Console.WriteLine("=== RELATIVE ROOT-DIRECTORY RENAME ===");
        Console.WriteLine("Workspace: " + root);

        IntPtr sourceHandle = CreateFileW(source,
            FILE_READ_ATTRIBUTES | DELETE_ACCESS | SYNCHRONIZE,
            SHARE_ALL, IntPtr.Zero, OPEN_EXISTING,
            BACKUP_SEMANTICS, IntPtr.Zero);

        if (sourceHandle == INVALID)
        {
            Console.WriteLine("SOURCE OPEN FAILED: " + Marshal.GetLastWin32Error());
            return;
        }

        IntPtr rootHandle = CreateFileW(root,
            FILE_READ_ATTRIBUTES | FILE_ADD_FILE | SYNCHRONIZE,
            SHARE_ALL, IntPtr.Zero, OPEN_EXISTING,
            BACKUP_SEMANTICS, IntPtr.Zero);

        if (rootHandle == INVALID)
        {
            Console.WriteLine("TARGET PARENT OPEN FAILED: " + Marshal.GetLastWin32Error());
            CloseHandle(sourceHandle);
            return;
        }

        try
        {
            string newName = "MovedOriginal";
            byte[] bytes = Encoding.Unicode.GetBytes(newName);

            int rootOffset = 8;
            int lengthOffset = rootOffset + IntPtr.Size;
            int nameOffset = lengthOffset + sizeof(uint);
            int size = nameOffset + bytes.Length;

            IntPtr buffer = Marshal.AllocHGlobal(size);

            try
            {
                Marshal.Copy(new byte[size], 0, buffer, size);
                Marshal.WriteByte(buffer, 0, 0);
                Marshal.WriteIntPtr(buffer, rootOffset, rootHandle);
                Marshal.WriteInt32(buffer, lengthOffset, bytes.Length);
                Marshal.Copy(bytes, 0, IntPtr.Add(buffer, nameOffset), bytes.Length);

                Console.WriteLine("Relative name: " + newName);
                Console.WriteLine("Name byte length: " + bytes.Length);
                Console.WriteLine("Buffer size: " + size);
                Console.WriteLine("Name bytes: " + BitConverter.ToString(bytes));

                bool ok = SetFileInformationByHandle(
                    sourceHandle, FILE_RENAME_INFO, buffer, (uint)size);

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
            CloseHandle(rootHandle);
            CloseHandle(sourceHandle);
        }

        Console.WriteLine("Source exists: " + Directory.Exists(source));
        Console.WriteLine("Target exists: " + Directory.Exists(target));

        foreach (string path in Directory.GetDirectories(root, "*",
                     SearchOption.AllDirectories))
        {
            string name = Path.GetFileName(path);
            Console.WriteLine("Actual directory: " + path);
            Console.WriteLine("Actual UTF-16: " +
                string.Join(" ", name.Select(c => ((int)c).ToString("X4"))));
        }

        Console.WriteLine("Workspace preserved: " + root);
    }
}
