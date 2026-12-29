using System;
using System.IO;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

internal static class Program
{
    private const uint FILE_READ_ATTRIBUTES = 0x0080;
    private const uint FILE_WRITE_DATA = 0x0002;
    private const uint SYNCHRONIZE = 0x00100000;
    private const uint FILE_SHARE_ALL = 0x00000007;
    private const uint FILE_OPEN = 1;
    private const uint WIN32_OPEN_EXISTING = 3;
    private const uint FILE_CREATE = 2;
    private const uint FILE_DIRECTORY_FILE = 0x00000001;
    private const uint FILE_NON_DIRECTORY_FILE = 0x00000040;
    private const uint FILE_OPEN_REPARSE_POINT = 0x00200000;
    private const uint OBJ_CASE_INSENSITIVE = 0x00000040;
    private const uint FSCTL_GET_REPARSE_POINT = 0x000900A8;
    private const uint IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003;

    private const int STATUS_SUCCESS = 0;
    private const int STATUS_OBJECT_NAME_COLLISION = unchecked((int)0xC0000035);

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
        public IntPtr Information;
    }

    [DllImport("ntdll.dll")]
    private static extern int NtCreateFile(
        out IntPtr FileHandle,
        uint DesiredAccess,
        ref OBJECT_ATTRIBUTES ObjectAttributes,
        out IO_STATUS_BLOCK IoStatusBlock,
        IntPtr AllocationSize,
        uint FileAttributes,
        uint ShareAccess,
        uint CreateDisposition,
        uint CreateOptions,
        IntPtr EaBuffer,
        uint EaLength);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(
        string fileName,
        uint desiredAccess,
        uint shareMode,
        IntPtr securityAttributes,
        uint creationDisposition,
        uint flagsAndAttributes,
        IntPtr templateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool DeviceIoControl(
        IntPtr device,
        uint controlCode,
        IntPtr inBuffer,
        uint inBufferSize,
        byte[] outBuffer,
        uint outBufferSize,
        out uint bytesReturned,
        IntPtr overlapped);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr handle);

    private static UNICODE_STRING MakeUnicodeString(string value, out IntPtr buffer)
    {
        byte[] bytes = Encoding.Unicode.GetBytes(value);
        buffer = Marshal.AllocHGlobal(bytes.Length + 2);
        Marshal.Copy(bytes, 0, buffer, bytes.Length);
        Marshal.WriteInt16(buffer, bytes.Length, 0);

        return new UNICODE_STRING
        {
            Length = checked((ushort)bytes.Length),
            MaximumLength = checked((ushort)(bytes.Length + 2)),
            Buffer = buffer
        };
    }

    private static int OpenNt(
        string name,
        IntPtr root,
        uint access,
        uint disposition,
        uint options,
        out IntPtr handle)
    {
        UNICODE_STRING unicode = MakeUnicodeString(name, out IntPtr nameBuffer);
        IntPtr attributesBuffer = IntPtr.Zero;

        try
        {
            attributesBuffer = Marshal.AllocHGlobal(Marshal.SizeOf<UNICODE_STRING>());
            Marshal.StructureToPtr(unicode, attributesBuffer, false);

            OBJECT_ATTRIBUTES attributes = new OBJECT_ATTRIBUTES
            {
                Length = Marshal.SizeOf<OBJECT_ATTRIBUTES>(),
                RootDirectory = root,
                ObjectName = attributesBuffer,
                Attributes = OBJ_CASE_INSENSITIVE
            };

            int status = NtCreateFile(
                out handle,
                access,
                ref attributes,
                out _,
                IntPtr.Zero,
                0,
                FILE_SHARE_ALL,
                disposition,
                options,
                IntPtr.Zero,
                0);

            return status;
        }
        finally
        {
            if (attributesBuffer != IntPtr.Zero)
                Marshal.FreeHGlobal(attributesBuffer);

            Marshal.FreeHGlobal(nameBuffer);
        }
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException(message);

        Console.WriteLine("PASS: " + message);
    }

    private static void Main()
    {
        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "ReparsePointWorkspace_" + Guid.NewGuid().ToString("N"));

        string root = Path.Combine(workspace, "root");
        string target = Path.Combine(workspace, "target");
        string junction = Path.Combine(root, "junction");
        string markerName = "relative_probe_marker.txt";

        IntPtr reparseHandle = IntPtr.Zero;
        IntPtr followedHandle = IntPtr.Zero;
        IntPtr markerHandle = IntPtr.Zero;

        Console.WriteLine("=== REPARSE POINT RUNTIME PROBE ===");
        Console.WriteLine("Architecture: " + RuntimeInformation.ProcessArchitecture);
        Console.WriteLine("Workspace: " + workspace);

        try
        {
            Directory.CreateDirectory(root);
            Directory.CreateDirectory(target);

            Console.WriteLine("\n1. Create a junction inside the isolated workspace");

            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe",
                Arguments = "/c mklink /J \"" + junction + "\" \"" + target + "\"",
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true
            };

            using (Process process = Process.Start(psi)
                ?? throw new InvalidOperationException("Could not start cmd.exe"))
            {
                string stdout = process.StandardOutput.ReadToEnd();
                string stderr = process.StandardError.ReadToEnd();
                process.WaitForExit();

                Console.WriteLine(stdout.Trim());
                if (!string.IsNullOrWhiteSpace(stderr))
                    Console.WriteLine(stderr.Trim());

                Require(process.ExitCode == 0, "junction creation command succeeded");
            }

            Require((File.GetAttributes(junction) & FileAttributes.ReparsePoint) != 0,
                "junction has ReparsePoint attribute");

            Console.WriteLine("\n2. Open the junction itself without following it");

            reparseHandle = CreateFileW(
                junction,
                FILE_READ_ATTRIBUTES,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                WIN32_OPEN_EXISTING,
                0x02000000 | 0x00200000,
                IntPtr.Zero);

            Require(reparseHandle != new IntPtr(-1),
                "junction opened with FILE_FLAG_OPEN_REPARSE_POINT");

            byte[] reparseBuffer = new byte[16 * 1024];

            Require(DeviceIoControl(
                reparseHandle,
                FSCTL_GET_REPARSE_POINT,
                IntPtr.Zero,
                0,
                reparseBuffer,
                (uint)reparseBuffer.Length,
                out uint returned,
                IntPtr.Zero),
                "FSCTL_GET_REPARSE_POINT succeeded");

            Require(returned >= 8, "reparse data contains a tag");

            uint tag = BitConverter.ToUInt32(reparseBuffer, 0);
            Console.WriteLine("Reparse tag: 0x" + tag.ToString("X8"));

            Require(tag == IO_REPARSE_TAG_MOUNT_POINT,
                "tag is IO_REPARSE_TAG_MOUNT_POINT");

            CloseHandle(reparseHandle);
            reparseHandle = IntPtr.Zero;

            Console.WriteLine("\n3. Open the junction normally (follow the target)");

            followedHandle = CreateFileW(
                junction,
                FILE_READ_ATTRIBUTES | FILE_WRITE_DATA | SYNCHRONIZE,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                WIN32_OPEN_EXISTING,
                0x02000000,
                IntPtr.Zero);

            Require(followedHandle != new IntPtr(-1),
                "ordinary directory open through junction succeeded");

            Console.WriteLine("\n4. Create a file relative to the opened directory handle");

            int status = OpenNt(
                markerName,
                followedHandle,
                FILE_WRITE_DATA | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                FILE_CREATE,
                FILE_NON_DIRECTORY_FILE,
                out markerHandle);

            Console.WriteLine("Relative NtCreateFile status: 0x" +
                unchecked((uint)status).ToString("X8"));

            Require(status == STATUS_SUCCESS,
                "relative file creation through followed junction succeeded");

            CloseHandle(markerHandle);
            markerHandle = IntPtr.Zero;

            string targetMarker = Path.Combine(target, markerName);
            string junctionMarker = Path.Combine(junction, markerName);

            Require(File.Exists(targetMarker),
                "created file exists in the junction target directory");

            Require(File.Exists(junctionMarker),
                "created file is reachable through the junction path");

            Console.WriteLine("\n5. Final result");
            Console.WriteLine("Target marker: " + targetMarker);
            Console.WriteLine("Junction marker: " + junctionMarker);
            Console.WriteLine("Workspace preserved; no cleanup performed.");
            Console.WriteLine("\nALL REPARSE POINT CHECKS PASSED");
        }
        catch (Exception ex)
        {
            Console.WriteLine("\nPROBE FAILED: " + ex);
            Environment.ExitCode = 1;
        }
        finally
        {
            if (markerHandle != IntPtr.Zero && markerHandle != new IntPtr(-1))
                CloseHandle(markerHandle);

            if (followedHandle != IntPtr.Zero && followedHandle != new IntPtr(-1))
                CloseHandle(followedHandle);

            if (reparseHandle != IntPtr.Zero && reparseHandle != new IntPtr(-1))
                CloseHandle(reparseHandle);
        }
    }
}