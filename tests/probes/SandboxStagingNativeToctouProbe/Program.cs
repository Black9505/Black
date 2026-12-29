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
    private const uint FILE_CREATE = 2;
    private const uint FILE_NON_DIRECTORY_FILE = 0x00000040;
    private const uint OBJ_CASE_INSENSITIVE = 0x00000040;
    private const int STATUS_SUCCESS = 0;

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

    [StructLayout(LayoutKind.Sequential)]
    private struct IO_STATUS_BLOCK
    {
        public IntPtr Status;
        public IntPtr Information;
    }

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
    private static extern bool CloseHandle(IntPtr handle);

    private static void Require(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException("FAIL: " + message);

        Console.WriteLine("PASS: " + message);
    }

    private static void CreateJunction(string link, string target)
    {
        var psi = new ProcessStartInfo
        {
            FileName = Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe",
            Arguments = "/c mklink /J \"" + link + "\" \"" + target + "\"",
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true
        };

        using var process = Process.Start(psi)
            ?? throw new InvalidOperationException("Could not start cmd.exe");

        string stdout = process.StandardOutput.ReadToEnd();
        string stderr = process.StandardError.ReadToEnd();
        process.WaitForExit();

        if (process.ExitCode != 0)
            throw new InvalidOperationException(
                "mklink failed: " + stdout + " " + stderr);

        Console.WriteLine(stdout.Trim());
    }

    private static void ReplaceJunction(string link, string newTarget)
    {
        Directory.Delete(link);
        CreateJunction(link, newTarget);
    }

    private static UNICODE_STRING MakeUnicodeString(
        string value, out IntPtr buffer)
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

    private static int CreateRelativeFile(
        string name, IntPtr rootHandle, out IntPtr fileHandle)
    {
        UNICODE_STRING unicode = MakeUnicodeString(name, out IntPtr nameBuffer);
        IntPtr objectNameBuffer = IntPtr.Zero;

        try
        {
            objectNameBuffer = Marshal.AllocHGlobal(
                Marshal.SizeOf<UNICODE_STRING>());

            Marshal.StructureToPtr(unicode, objectNameBuffer, false);

            OBJECT_ATTRIBUTES attributes = new OBJECT_ATTRIBUTES
            {
                Length = Marshal.SizeOf<OBJECT_ATTRIBUTES>(),
                RootDirectory = rootHandle,
                ObjectName = objectNameBuffer,
                Attributes = OBJ_CASE_INSENSITIVE
            };

            return NtCreateFile(
                out fileHandle,
                FILE_WRITE_DATA | FILE_READ_ATTRIBUTES | SYNCHRONIZE,
                ref attributes,
                out _,
                IntPtr.Zero,
                0,
                FILE_SHARE_ALL,
                FILE_CREATE,
                FILE_NON_DIRECTORY_FILE,
                IntPtr.Zero,
                0);
        }
        finally
        {
            if (objectNameBuffer != IntPtr.Zero)
                Marshal.FreeHGlobal(objectNameBuffer);

            Marshal.FreeHGlobal(nameBuffer);
        }
    }

    private static void Main()
    {
        string workspace = Path.Combine(
            AppContext.BaseDirectory,
            "ToctouWorkspace_" + Guid.NewGuid().ToString("N"));

        string markerA = "path_reopen_marker.txt";
        string markerB = "handle_relative_marker.txt";

        Console.WriteLine("=== CONTROLLED TOCTOU PROBE ===");
        Console.WriteLine("Architecture: " +
            RuntimeInformation.ProcessArchitecture);
        Console.WriteLine("Workspace: " + workspace);

        try
        {
            // TEST A: check path, replace junction, reopen path.
            Console.WriteLine("\n=== TEST A: PATH REOPEN AFTER CHECK ===");

            string aRoot = Path.Combine(workspace, "A_root");
            string aOriginal = Path.Combine(workspace, "A_original");
            string aReplacement = Path.Combine(workspace, "A_replacement");
            string aLink = Path.Combine(aRoot, "junction");

            Directory.CreateDirectory(aRoot);
            Directory.CreateDirectory(aOriginal);
            Directory.CreateDirectory(aReplacement);

            CreateJunction(aLink, aOriginal);

            Require(
                (File.GetAttributes(aLink) & FileAttributes.ReparsePoint) != 0,
                "initial junction is identified as a reparse point");

            ReplaceJunction(aLink, aReplacement);

            Require(
                (File.GetAttributes(aLink) & FileAttributes.ReparsePoint) != 0,
                "replacement junction is also a reparse point");

            File.WriteAllText(Path.Combine(aLink, markerA), "TEST_A");

            Require(
                File.Exists(Path.Combine(aReplacement, markerA)),
                "path-based write reached replacement target");

            Require(
                !File.Exists(Path.Combine(aOriginal, markerA)),
                "path-based write did not reach original target");

            // TEST B: open directory handle, replace junction, write by handle.
            Console.WriteLine("\n=== TEST B: WRITE THROUGH PRESERVED HANDLE ===");

            string bRoot = Path.Combine(workspace, "B_root");
            string bOriginal = Path.Combine(workspace, "B_original");
            string bReplacement = Path.Combine(workspace, "B_replacement");
            string bLink = Path.Combine(bRoot, "junction");

            Directory.CreateDirectory(bRoot);
            Directory.CreateDirectory(bOriginal);
            Directory.CreateDirectory(bReplacement);

            CreateJunction(bLink, bOriginal);

            IntPtr directoryHandle = CreateFileW(
                bLink,
                FILE_READ_ATTRIBUTES | FILE_WRITE_DATA | SYNCHRONIZE,
                FILE_SHARE_ALL,
                IntPtr.Zero,
                3,
                0x02000000,
                IntPtr.Zero);

            Require(
                directoryHandle != new IntPtr(-1),
                "original target opened through junction");

            try
            {
                ReplaceJunction(bLink, bReplacement);

                Require(
                    (File.GetAttributes(bLink) & FileAttributes.ReparsePoint) != 0,
                    "junction replaced while original directory handle remains open");

                int status = CreateRelativeFile(
                    markerB, directoryHandle, out IntPtr fileHandle);

                Console.WriteLine("NtCreateFile status: 0x" +
                    unchecked((uint)status).ToString("X8"));

                Require(status == STATUS_SUCCESS,
                    "relative NtCreateFile succeeded through preserved handle");

                if (fileHandle != IntPtr.Zero &&
                    fileHandle != new IntPtr(-1))
                {
                    CloseHandle(fileHandle);
                }

                Require(
                    File.Exists(Path.Combine(bOriginal, markerB)),
                    "handle-relative write reached original target");

                Require(
                    !File.Exists(Path.Combine(bReplacement, markerB)),
                    "handle-relative write did not reach replacement target");
            }
            finally
            {
                CloseHandle(directoryHandle);
            }

            Console.WriteLine("\n=== FINAL RESULT ===");
            Console.WriteLine("Workspace preserved: " + workspace);
            Console.WriteLine("No cleanup performed.");
            Console.WriteLine("ALL CONTROLLED TOCTOU CHECKS PASSED");
        }
        catch (Exception ex)
        {
            Console.WriteLine("\nPROBE FAILED: " + ex);
            Environment.ExitCode = 1;
        }
    }
}