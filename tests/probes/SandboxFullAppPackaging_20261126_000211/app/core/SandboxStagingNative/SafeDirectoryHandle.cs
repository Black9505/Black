using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace SandboxStagingNative;

/// <summary>
/// Owns a Windows directory handle and releases it exactly once.
/// This type does not open directories or perform filesystem operations.
/// </summary>
internal sealed class SafeDirectoryHandle : SafeHandleZeroOrMinusOneIsInvalid
{
    internal SafeDirectoryHandle(IntPtr existingHandle, bool ownsHandle = true)
        : base(ownsHandle)
    {
        SetHandle(existingHandle);
    }

    protected override bool ReleaseHandle()
    {
        return NativeMethods.CloseHandle(handle);
    }

    private static class NativeMethods
    {
        [DllImport(
            "kernel32.dll",
            EntryPoint = "CloseHandle",
            ExactSpelling = true,
            SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool CloseHandle(IntPtr handle);
    }
}