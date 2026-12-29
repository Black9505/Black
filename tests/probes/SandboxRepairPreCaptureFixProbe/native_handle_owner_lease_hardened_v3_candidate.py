from __future__ import annotations

import ctypes
import threading
from contextlib import contextmanager


class NativeHandleOwner:
    """Owns one native HANDLE and provides synchronized borrow leases.

    New borrows are rejected after close begins.
    close() waits for active borrows to finish.

    A thread cannot close the owner while it holds one of its own borrows.
    If waiting for active borrows is interrupted, closing is cancelled and
    another close() call may safely retry.

    If close_func raises, the owner is finalized and will not retry the
    native close operation. This avoids potentially closing a recycled
    HANDLE twice, but does not prove that the operating system released it.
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
        self._borrowers = {}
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
        borrower_thread = threading.get_ident()

        with self._condition:
            if self._closing or self._closed:
                raise RuntimeError("Cannot borrow a closing or closed HANDLE")

            self._active_borrows += 1
            self._borrowers[borrower_thread] = (
                self._borrowers.get(borrower_thread, 0) + 1
            )
            handle = self._handle

        try:
            yield handle
        finally:
            with self._condition:
                count = self._borrowers.get(borrower_thread, 0)

                if count <= 1:
                    self._borrowers.pop(borrower_thread, None)
                else:
                    self._borrowers[borrower_thread] = count - 1

                self._active_borrows -= 1

                if self._active_borrows == 0:
                    self._condition.notify_all()

    def close(self):
        current_thread = threading.get_ident()
        owns_closing = False
        callback_attempted = False

        try:
            with self._condition:
                if self._borrowers.get(current_thread, 0):
                    raise RuntimeError(
                        "Cannot close HANDLE while this thread holds a borrow"
                    )

                if self._closed:
                    return False

                while self._closing and not self._closed:
                    self._condition.wait()

                if self._closed:
                    return False

                # Set ownership first. If an asynchronous exception arrives
                # before _closing is set, cleanup remains harmless.
                owns_closing = True
                self._closing = True

                while self._active_borrows:
                    self._condition.wait()

                handle = self._handle
                close_func = self._close_func

            # This assignment is deliberately inside the outer try.
            # Any exception after leaving the condition is now handled.
            callback_attempted = True
            close_func(handle)

        except BaseException:
            if owns_closing:
                with self._condition:
                    if callback_attempted:
                        # Do not retry a callback that may have partially
                        # closed or released a HANDLE that could be recycled.
                        self._closed = True

                    self._closing = False
                    self._condition.notify_all()
            raise

        else:
            if owns_closing:
                with self._condition:
                    self._closed = True
                    self._closing = False
                    self._condition.notify_all()

            return True
