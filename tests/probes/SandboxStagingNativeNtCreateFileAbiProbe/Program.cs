using System;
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
    private static void Check(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException("ABI CHECK FAILED: " + message);
    }

    private static int Offset<T>(string field)
    {
        return Marshal.OffsetOf<T>(field).ToInt32();
    }

    private static void Main()
    {
        Console.WriteLine("=== NTCREATEFILE ABI PROBE ===");
        Console.WriteLine($"OS: {RuntimeInformation.OSDescription}");
        Console.WriteLine($"Process architecture: {RuntimeInformation.ProcessArchitecture}");
        Console.WriteLine($"Pointer size: {IntPtr.Size}");

        Check(OperatingSystem.IsWindows(), "Windows is required.");
        Check(IntPtr.Size == 8, "This probe expects a 64-bit process.");

        int unicodeSize = Marshal.SizeOf<UnicodeString>();
        int objectSize = Marshal.SizeOf<ObjectAttributes>();
        int ioSize = Marshal.SizeOf<IoStatusBlock>();

        Console.WriteLine();
        Console.WriteLine($"UNICODE_STRING size: {unicodeSize}");
        Console.WriteLine($"  Buffer offset: {Offset<UnicodeString>(nameof(UnicodeString.Buffer))}");

        Console.WriteLine($"OBJECT_ATTRIBUTES size: {objectSize}");
        Console.WriteLine($"  RootDirectory offset: {Offset<ObjectAttributes>(nameof(ObjectAttributes.RootDirectory))}");
        Console.WriteLine($"  ObjectName offset: {Offset<ObjectAttributes>(nameof(ObjectAttributes.ObjectName))}");
        Console.WriteLine($"  Attributes offset: {Offset<ObjectAttributes>(nameof(ObjectAttributes.Attributes))}");
        Console.WriteLine($"  SecurityDescriptor offset: {Offset<ObjectAttributes>(nameof(ObjectAttributes.SecurityDescriptor))}");
        Console.WriteLine($"  SecurityQualityOfService offset: {Offset<ObjectAttributes>(nameof(ObjectAttributes.SecurityQualityOfService))}");

        Console.WriteLine($"IO_STATUS_BLOCK size: {ioSize}");
        Console.WriteLine($"  Information offset: {Offset<IoStatusBlock>(nameof(IoStatusBlock.Information))}");

        Check(unicodeSize == 16, "UNICODE_STRING must be 16 bytes.");
        Check(Offset<UnicodeString>(nameof(UnicodeString.Buffer)) == 8,
            "UNICODE_STRING.Buffer offset must be 8.");

        Check(objectSize == 48, "OBJECT_ATTRIBUTES must be 48 bytes.");
        Check(Offset<ObjectAttributes>(nameof(ObjectAttributes.RootDirectory)) == 8,
            "RootDirectory offset must be 8.");
        Check(Offset<ObjectAttributes>(nameof(ObjectAttributes.ObjectName)) == 16,
            "ObjectName offset must be 16.");
        Check(Offset<ObjectAttributes>(nameof(ObjectAttributes.Attributes)) == 24,
            "Attributes offset must be 24.");
        Check(Offset<ObjectAttributes>(nameof(ObjectAttributes.SecurityDescriptor)) == 32,
            "SecurityDescriptor offset must be 32.");
        Check(Offset<ObjectAttributes>(nameof(ObjectAttributes.SecurityQualityOfService)) == 40,
            "SecurityQualityOfService offset must be 40.");

        Check(ioSize == 16, "IO_STATUS_BLOCK must be 16 bytes.");
        Check(Offset<IoStatusBlock>(nameof(IoStatusBlock.Information)) == 8,
            "IO_STATUS_BLOCK.Information offset must be 8.");

        Console.WriteLine();
        Console.WriteLine("ALL ABI CHECKS PASSED");
    }
}