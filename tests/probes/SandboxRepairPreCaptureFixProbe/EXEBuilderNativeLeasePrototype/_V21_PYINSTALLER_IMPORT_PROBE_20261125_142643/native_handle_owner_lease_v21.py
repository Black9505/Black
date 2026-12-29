from __future__ import annotations

import ctypes
import threading
from collections.abc import Mapping
from types import MappingProxyType
from contextlib import contextmanager


_LEASE_CREATION_TOKEN = object()


class NativeHandleLease:
    """Thread-bound scoped capability for registered native-handle operations.

    The lease never intentionally returns the owned HANDLE through its API.
    Registered adapters are trusted code and must not retain or expose it.
    This Python wrapper is an API boundary, not a security boundary.
    """

    __slots__ = ("__owner", "__thread_id", "__active")

    def __init__(self, owner, thread_id, *, _creation_token=None):
        if _creation_token is not _LEASE_CREATION_TOKEN:
            raise RuntimeError(
                "HANDLE leases must be created by NativeHandleOwner.borrow()"
            )

        self.__owner = owner
        self.__thread_id = thread_id
        self.__active = True

    def invoke(self, operation_name, *args, **kwargs):
        if not self.__active:
            raise RuntimeError("HANDLE lease is no longer active")

        if threading.get_ident() != self.__thread_id:
            raise RuntimeError("HANDLE lease may only be used by its creating thread")

        if not isinstance(operation_name, str) or not operation_name:
            raise TypeError("operation_name must be a non-empty string")

        owner = self.__owner

        with owner._condition:
            if self not in owner._leases:
                raise RuntimeError(
                    "HANDLE lease is not registered as active by its owner"
                )
            if owner._borrowers.get(self.__thread_id, 0) <= 0:
                raise RuntimeError(
                    "HANDLE lease has no active owner borrow"
                )

        try:
            operation = owner._operations[operation_name]
        except KeyError:
            raise KeyError(
                "HANDLE operation is not registered: " + operation_name
            ) from None

        # The adapter runs without the owner's Condition lock held.
        # Adapters are trusted and must not retain or expose the raw HANDLE.
        return operation(owner._handle, *args, **kwargs)

    def _deactivate(self):
        self.__active = False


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

    def __init__(self, handle, close_func, operations=None):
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

        if operations is None:
            operations = {}
        if not isinstance(operations, Mapping):
            raise TypeError("operations must be a mapping of names to callables")

        normalized_operations = dict(operations)
        for name, operation in normalized_operations.items():
            if not isinstance(name, str) or not name:
                raise ValueError("operation names must be non-empty strings")
            if not callable(operation):
                raise TypeError("every registered operation must be callable")

        self._handle = handle
        self._close_func = close_func
        self._operations = MappingProxyType(normalized_operations)
        self._condition = threading.Condition()
        self._active_borrows = 0
        self._borrowers = {}
        self._leases = set()
        self._closing = False
        self._closing_thread = None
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
        registered = False

        # Acquire explicitly: __enter__ can itself be interrupted after
        # the underlying lock has already been acquired.
        try:
            self._condition.acquire()
        except BaseException as primary_error:
            cleanup_error = None

            while True:
                try:
                    if self._condition._is_owned():
                        self._condition.release()
                    break
                except BaseException as exc:
                    if cleanup_error is None:
                        cleanup_error = exc

            if cleanup_error is not None:
                try:
                    primary_error.add_note(
                        "Additional initial acquire cleanup interruption: "
                        + repr(cleanup_error)
                    )
                except BaseException:
                    pass
            raise

        try:
            if self._closing or self._closed:
                raise RuntimeError(
                    "Cannot borrow a closing or closed HANDLE"
                )

            previous_count = self._borrowers.get(borrower_thread, 0)

            try:
                self._borrowers[borrower_thread] = previous_count + 1
            except BaseException as primary_error:
                cleanup_error = None

                # Roll back even if a custom dict mutates and then raises.
                try:
                    if previous_count:
                        dict.__setitem__(
                            self._borrowers,
                            borrower_thread,
                            previous_count
                        )
                    else:
                        dict.pop(self._borrowers, borrower_thread, None)
                except BaseException as exc:
                    cleanup_error = exc

                if cleanup_error is not None:
                    try:
                        primary_error.add_note(
                            "Borrower registry rollback failed: "
                            + repr(cleanup_error)
                        )
                    except BaseException:
                        pass

                raise

            self._active_borrows += 1
            registered = True

        except BaseException as primary_error:
            cleanup_error = None

            while True:
                try:
                    if self._condition._is_owned():
                        self._condition.release()
                    break
                except BaseException as exc:
                    if cleanup_error is None:
                        cleanup_error = exc

            if cleanup_error is not None:
                try:
                    primary_error.add_note(
                        "Additional borrow registration cleanup interruption: "
                        + repr(cleanup_error)
                    )
                except BaseException:
                    pass
            raise

        entry_release_error = None

        while True:
            try:
                if self._condition._is_owned():
                    self._condition.release()
                break
            except BaseException as exc:
                if entry_release_error is None:
                    entry_release_error = exc

        lease = None
        try:
            if entry_release_error is not None:
                raise entry_release_error

            lease = NativeHandleLease(
                self,
                borrower_thread,
                _creation_token=_LEASE_CREATION_TOKEN,
            )

            with self._condition:
                self._leases.add(lease)

            yield lease

        finally:
            if lease is not None:
                lease._deactivate()

            if registered:
                primary_error = __import__("sys").exc_info()[1]
                cleanup_error = None

                while True:
                    try:
                        self._condition.acquire()
                        break
                    except BaseException as exc:
                        if cleanup_error is None:
                            cleanup_error = exc

                        # acquire() may raise after the underlying RLock
                        # has already been acquired. Remove that level
                        # before retrying, or cleanup leaks the lock.
                        while True:
                            try:
                                if self._condition._is_owned():
                                    self._condition.release()
                                break
                            except BaseException as cleanup_exc:
                                try:
                                    exc.add_note(
                                        "Borrow cleanup acquire cleanup interruption: "
                                        + repr(cleanup_exc)
                                    )
                                except BaseException:
                                    pass

                try:
                    registry_error = None

                    if lease is not None:
                        try:
                            self._leases.discard(lease)
                        except BaseException as exc:
                            registry_error = exc

                    try:
                        # Use base dict operations to bypass overridden subclass methods.
                        count = dict.get(self._borrowers, borrower_thread, 0)
                        if count <= 1:
                            dict.pop(self._borrowers, borrower_thread, None)
                        else:
                            dict.__setitem__(
                                self._borrowers, borrower_thread, count - 1
                            )
                    except BaseException as exc:
                        registry_error = exc
                        try:
                            dict.pop(self._borrowers, borrower_thread, None)
                        except BaseException as repair_exc:
                            try:
                                exc.add_note(
                                    "Borrower registry repair failed: " + repr(repair_exc)
                                )
                            except BaseException:
                                pass
                    finally:
                        self._active_borrows -= 1
                        if self._active_borrows == 0:
                            try:
                                self._condition.notify_all()
                            except BaseException as notify_error:
                                if registry_error is None:
                                    registry_error = notify_error
                                else:
                                    try:
                                        registry_error.add_note(
                                            "Borrow notification error: " + repr(notify_error)
                                        )
                                    except BaseException:
                                        pass
                    
                    if registry_error is not None:
                        if cleanup_error is None:
                            cleanup_error = registry_error
                        else:
                            try:
                                cleanup_error.add_note(
                                    "Borrower registry cleanup error: " + repr(registry_error)
                                )
                            except BaseException:
                                pass

                finally:
                    while True:
                        try:
                            if self._condition._is_owned():
                                self._condition.release()
                            break
                        except BaseException as exc:
                            if cleanup_error is None:
                                cleanup_error = exc

                if cleanup_error is not None:
                    if primary_error is not None:
                        try:
                            primary_error.add_note(
                                "Additional borrow cleanup interruption: "
                                + repr(cleanup_error)
                            )
                        except BaseException:
                            pass
                    else:
                        raise cleanup_error

    def close(self):
        current_thread = threading.get_ident()
        owns_closing = False
        callback_started = False
        handle = None
        close_func = None

        try:
            # __enter__/acquire may be interrupted after the underlying
            # lock has already been acquired. Release it before propagating.
            try:
                self._condition.acquire()
            except BaseException as primary_error:
                cleanup_error = None

                while True:
                    try:
                        if self._condition._is_owned():
                            self._condition.release()
                        break
                    except BaseException as exc:
                        if cleanup_error is None:
                            cleanup_error = exc

                if cleanup_error is not None:
                    try:
                        primary_error.add_note(
                            "Initial close acquire cleanup interruption: "
                            + repr(cleanup_error)
                        )
                    except BaseException:
                        pass
                raise

            try:
                if self._borrowers.get(current_thread, 0):
                    raise RuntimeError(
                        "Cannot close HANDLE while this thread holds a borrow"
                    )

                if self._closed:
                    return False

                # The callback owner must not wait for itself.
                while self._closing and not self._closed:
                    if self._closing_thread == current_thread:
                        return False
                    self._condition.wait()

                if self._closed:
                    return False

                self._closing = True
                self._closing_thread = current_thread
                owns_closing = True

                while self._active_borrows:
                    self._condition.wait()

                handle = self._handle
                close_func = self._close_func
            finally:
                release_primary_error = __import__("sys").exc_info()[1]
                release_error = None
                while True:
                    try:
                        if self._condition._is_owned():
                            self._condition.release()
                        break
                    except BaseException as exc:
                        if release_error is None:
                            release_error = exc
                if release_error is not None:
                    if release_primary_error is not None:
                        try:
                            release_primary_error.add_note(
                                "Initial close release interruption: " + repr(release_error)
                            )
                        except BaseException:
                            pass
                    else:
                        raise release_error

            # From this point onward, a callback failure is treated as
            # an attempted native close. Never retry an ambiguous close.
            callback_started = True
            close_func(handle)
            return True

        finally:
            if owns_closing:
                primary_error = __import__("sys").exc_info()[1]
                # Retry an interrupted acquire before finalizing state.
                # The native close callback is never repeated here.
                finalization_error = None

                while True:
                    try:
                        self._condition.acquire()
                        break
                    except BaseException as exc:
                        if finalization_error is None:
                            finalization_error = exc

                        # acquire() may raise after the underlying RLock
                        # has already been acquired. Remove that level
                        # before retrying, or the final release leaks it.
                        while True:
                            try:
                                if self._condition._is_owned():
                                    self._condition.release()
                                break
                            except BaseException as cleanup_exc:
                                try:
                                    exc.add_note(
                                        "Finalization acquire cleanup interruption: "
                                        + repr(cleanup_exc)
                                    )
                                except BaseException:
                                    pass

                try:
                    if callback_started:
                        self._closed = True

                    self._closing = False
                    self._closing_thread = None

                    try:
                        self._condition.notify_all()
                    except BaseException as notify_error:
                        if finalization_error is None:
                            finalization_error = notify_error
                        else:
                            try:
                                finalization_error.add_note(
                                    "Finalization notification interruption: "
                                    + repr(notify_error)
                                )
                            except BaseException:
                                pass
                finally:
                    while True:
                        try:
                            if self._condition._is_owned():
                                self._condition.release()
                            break
                        except BaseException as exc:
                            if finalization_error is None:
                                finalization_error = exc
                            else:
                                try:
                                    finalization_error.add_note(
                                        "Finalization release interruption: " + repr(exc)
                                    )
                                except BaseException:
                                    pass

                # Preserve an active callback/body exception. A secondary
                # finalization interruption is attached as a diagnostic note.
                # If there is no primary exception, propagate it normally.
                if finalization_error is not None:
                    if primary_error is not None:
                        try:
                            primary_error.add_note(
                                "Additional finalization interruption: "
                                + repr(finalization_error)
                            )
                        except BaseException:
                            pass

                        # Preserve nested diagnostics accumulated while
                        # recovering from multiple finalization failures.
                        for detail in getattr(
                            finalization_error, "__notes__", ()
                        ):
                            try:
                                primary_error.add_note(
                                    "Finalization detail: " + str(detail)
                                )
                            except BaseException:
                                pass
                    else:
                        raise finalization_error
