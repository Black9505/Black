from __future__ import annotations

import ctypes
import threading
from contextlib import contextmanager


class NativeHandleOwner:
    """Owns one native HANDLE and provides synchronized borrow leases.

    New borrows are rejected after close begins.
    close() waits for all active borrows to finish.

    Do not call close() from inside a borrow held by the same thread:
    that would wait for the caller's own lease.
    """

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
        self._condition = threading.Condition()
        self._active_borrows = 0
        self._closing = False
        self._closed = False

    @property
    def closed(self):
        with self._condition:
            return self._closed

    @property
    def active_borrows(self):
        with self._condition:
            return self._active_borrows

    @contextmanager
    def borrow(self):
        with self._condition:
            if self._closing or self._closed:
                raise RuntimeError("Cannot borrow a closing or closed HANDLE")

            self._active_borrows += 1
            handle = self._handle

        try:
            yield handle
        finally:
            with self._condition:
                self._active_borrows -= 1
                if self._active_borrows == 0:
                    self._condition.notify_all()

    def close(self):
        with self._condition:
            if self._closed:
                return False

            if self._closing:
                while not self._closed:
                    self._condition.wait()
                return False

            self._closing = True

            while self._active_borrows:
                self._condition.wait()

            handle = self._handle
            close_func = self._close_func

        # External cleanup is deliberately outside the condition lock.
        try:
            close_func(handle)
        finally:
            with self._condition:
                self._closed = True
                self._condition.notify_all()

        return True
