using System;
using System.Reflection;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

internal static class Program
{
    private const int ErrorInvalidHandle = 6;

    private static Type _handleType = null!;
    private static ConstructorInfo _constructor = null!;

    [DllImport("kernel32.dll", EntryPoint = "CreateEventW",
        CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateEvent(
        IntPtr eventAttributes,
        [MarshalAs(UnmanagedType.Bool)] bool manualReset,
        [MarshalAs(UnmanagedType.Bool)] bool initialState,
        string? name);

    [DllImport("kernel32.dll", EntryPoint = "GetHandleInformation",
        SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetHandleInformation(
        IntPtr handle,
        out uint flags);

    [DllImport("kernel32.dll", EntryPoint = "CloseHandle",
        SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr handle);

    private static void Main(string[] args)
    {
        if (args.Length != 1)
            throw new ArgumentException("Pass the production DLL path.");

        var assembly = Assembly.LoadFrom(args[0]);

        _handleType = assembly.GetType(
            "SandboxStagingNative.SafeDirectoryHandle",
            throwOnError: true)!;

        _constructor = _handleType.GetConstructor(
            BindingFlags.Instance | BindingFlags.NonPublic,
            binder: null,
            types: new[] { typeof(IntPtr), typeof(bool) },
            modifiers: null)
            ?? throw new InvalidOperationException(
                "Expected internal constructor was not found.");

        Console.WriteLine("=== SAFEDIRECTORYHANDLE TESTS ===");

        TestOwnedHandleCloses();
        TestDoubleDispose();
        TestNonOwnedHandleRemainsOpen();
        TestInvalidHandles();
        TestDisposeDuringException();

        Console.WriteLine();
        Console.WriteLine("ALL 5 TESTS PASSED");
    }

    private static SafeHandle Create(IntPtr raw, bool owns)
    {
        return (SafeHandle)_constructor.Invoke(new object[] { raw, owns });
    }

    private static IntPtr CreateTestHandle()
    {
        IntPtr handle = CreateEvent(IntPtr.Zero, false, false, null);

        if (handle == IntPtr.Zero)
            throw new InvalidOperationException(
                $"CreateEventW failed: {Marshal.GetLastWin32Error()}");

        return handle;
    }

    private static bool IsHandleOpen(IntPtr handle)
    {
        return GetHandleInformation(handle, out _);
    }

    private static void Assert(bool condition, string message)
    {
        if (!condition)
            throw new InvalidOperationException("FAIL: " + message);
    }

    private static void TestOwnedHandleCloses()
    {
        IntPtr raw = CreateTestHandle();
        Assert(IsHandleOpen(raw), "Test event should initially be open.");

        SafeHandle wrapped = Create(raw, true);
        wrapped.Dispose();

        Assert(!IsHandleOpen(raw), "Owned handle was not closed.");
        Assert(wrapped.IsClosed, "SafeHandle should report IsClosed.");

        Console.WriteLine("PASS: owned handle closes");
    }

    private static void TestDoubleDispose()
    {
        IntPtr raw = CreateTestHandle();
        SafeHandle wrapped = Create(raw, true);

        wrapped.Dispose();
        wrapped.Dispose();

        Assert(!IsHandleOpen(raw), "Handle should remain closed.");
        Assert(wrapped.IsClosed, "Handle should remain marked closed.");

        Console.WriteLine("PASS: repeated Dispose");
    }

    private static void TestNonOwnedHandleRemainsOpen()
    {
        IntPtr raw = CreateTestHandle();
        SafeHandle wrapped = Create(raw, false);

        wrapped.Dispose();

        Assert(IsHandleOpen(raw),
            "Non-owned handle was unexpectedly closed.");

        Assert(CloseHandle(raw),
            "Test cleanup could not close the original handle.");

        Assert(!IsHandleOpen(raw),
            "Explicitly closed handle should be invalid.");

        Console.WriteLine("PASS: non-owned handle remains open");
    }

    private static void TestInvalidHandles()
    {
        SafeHandle zero = Create(IntPtr.Zero, true);
        Assert(zero.IsInvalid, "Zero handle should be invalid.");
        zero.Dispose();

        SafeHandle minusOne = Create(new IntPtr(-1), true);
        Assert(minusOne.IsInvalid, "Minus-one handle should be invalid.");
        minusOne.Dispose();

        Console.WriteLine("PASS: zero and minus-one handles");
    }

    private static void TestDisposeDuringException()
    {
        IntPtr raw = CreateTestHandle();

        try
        {
            using SafeHandle wrapped = Create(raw, true);
            throw new InvalidOperationException("Expected test exception.");
        }
        catch (InvalidOperationException ex)
            when (ex.Message == "Expected test exception.")
        {
            // Expected exception. The using scope must already be disposed.
        }

        Assert(!IsHandleOpen(raw),
            "Handle was not closed during exception unwinding.");

        Console.WriteLine("PASS: disposal during exception");
    }
}