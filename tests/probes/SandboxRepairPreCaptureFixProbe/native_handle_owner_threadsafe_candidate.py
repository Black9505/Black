from __future__ import annotations

import ctypes
import threading


class NativeHandleOwner:
    """Thread-safe owner for one native HANDLE."""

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
        self._lock = threading.Lock()

    @property
    def handle(self):
        with self._lock:
            if self._closed:
                raise RuntimeError("HANDLE owner is already closed")
            return self._handle

    @property
    def closed(self):
        with self._lock:
            return self._closed

    def __enter__(self):
        with self._lock:
            if self._closed:
                raise RuntimeError("Cannot enter a closed HANDLE owner")
            return self

    def close(self):
        with self._lock:
            if self._closed:
                return False

            # Claim ownership exactly once while holding the lock.
            self._closed = True
            handle = self._handle
            close_func = self._close_func

        # Do not hold the internal lock while invoking external code.
        close_func(handle)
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
