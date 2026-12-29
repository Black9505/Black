from __future__ import annotations

import ctypes


class NativeHandleOwner:
    """Owns one native HANDLE and closes it at most once."""

    def __init__(self, handle, close_func):
        if isinstance(handle, ctypes.c_void_p):
            normalized = handle.value
        else:
            normalized = handle

        if (
            isinstance(normalized, bool)
            or not isinstance(normalized, int)
            or normalized in (0, -1, 0xFFFFFFFFFFFFFFFF)
        ):
            raise ValueError("Cannot own an invalid HANDLE")

        if not callable(close_func):
            raise TypeError("close_func must be callable")

        self._handle = handle
        self._close_func = close_func
        self._closed = False

    @property
    def handle(self):
        if self._closed:
            raise RuntimeError("HANDLE owner is already closed")
        return self._handle

    @property
    def closed(self):
        return self._closed

    def __enter__(self):
        if self._closed:
            raise RuntimeError("Cannot enter a closed HANDLE owner")
        return self

    def close(self):
        if self._closed:
            return False

        # Mark closed before calling external cleanup.
        # A failed CloseHandle call must not cause an unsafe retry.
        self._closed = True
        self._close_func(self._handle)
        return True

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self.close()
        except BaseException as close_error:
            if exc_value is not None:
                raise BaseExceptionGroup(
                    "Operation and HANDLE cleanup both failed",
                    [exc_value, close_error],
                ) from None
            raise

        return False
