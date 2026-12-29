import hashlib
import os
import re
import tempfile
from pathlib import Path


class BlobStoreError(RuntimeError):
    """Base error for blob store failures."""


class BlobNotFoundError(BlobStoreError):
    """Requested blob does not exist."""


class BlobIntegrityError(BlobStoreError):
    """Blob content does not match its content-addressed identity."""




# Windows HANDLE-based blob reader.
# This is a defensive candidate, not a complete filesystem security boundary.

MAX_BLOB_SIZE = 1024 ** 3


def _read_blob_windows_handle(path, expected_digest, collect_data=False):
    import hashlib
    import os
    import ctypes
    from ctypes import wintypes

    if os.name != "nt":
        raise BlobStoreError("Windows HANDLE reader is available only on Windows")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    GENERIC_READ = 2147483648
    FILE_SHARE_READ = 1
    OPEN_EXISTING = 3
    FILE_FLAG_OPEN_REPARSE_POINT = 2097152
    FILE_ATTRIBUTE_DIRECTORY = 16
    FILE_ATTRIBUTE_REPARSE_POINT = 1024
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class FILETIME(ctypes.Structure):
        _fields_ = [
            ("dwLowDateTime", wintypes.DWORD),
            ("dwHighDateTime", wintypes.DWORD),
        ]

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTime", FILETIME),
            ("ftLastAccessTime", FILETIME),
            ("ftLastWriteTime", FILETIME),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(BY_HANDLE_FILE_INFORMATION)
    ]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.GetFileSizeEx.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(ctypes.c_longlong)
    ]
    kernel32.GetFileSizeEx.restype = wintypes.BOOL
    kernel32.ReadFile.argtypes = [
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    ]
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.CreateFileW(
        str(path), GENERIC_READ, FILE_SHARE_READ,
        None, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, None
    )

    if handle == INVALID_HANDLE_VALUE:
        error = ctypes.get_last_error()
        if error in (2, 3):
            raise BlobNotFoundError(f"Blob not found: {path}")
        raise BlobStoreError(
            f"CreateFileW failed with Windows error {error}: {path}"
        )

    try:
        def read_info():
            info = BY_HANDLE_FILE_INFORMATION()
            if not kernel32.GetFileInformationByHandle(
                handle, ctypes.byref(info)
            ):
                error = ctypes.get_last_error()
                raise BlobStoreError(
                    f"GetFileInformationByHandle failed: Windows error {error}"
                )
            return info

        before = read_info()
        attrs = before.dwFileAttributes

        if attrs & FILE_ATTRIBUTE_REPARSE_POINT:
            raise BlobStoreError("Blob must not be a reparse point")
        if attrs & FILE_ATTRIBUTE_DIRECTORY:
            raise BlobStoreError("Blob path refers to a directory")
        if before.nNumberOfLinks != 1:
            raise BlobStoreError("Blob must have exactly one hard link")

        size = ctypes.c_longlong()
        if not kernel32.GetFileSizeEx(handle, ctypes.byref(size)):
            error = ctypes.get_last_error()
            raise BlobStoreError(
                f"GetFileSizeEx failed: Windows error {error}"
            )

        expected_size_from_info = (
            int(before.nFileSizeHigh) << 32
        ) | int(before.nFileSizeLow)

        if size.value < 0 or size.value != expected_size_from_info:
            raise BlobStoreError("Blob size metadata is inconsistent")
        if size.value > MAX_BLOB_SIZE:
            raise BlobStoreError("Blob exceeds the 1 GiB size limit")

        digest = hashlib.sha256()
        output = bytearray() if collect_data else None
        remaining = int(size.value)
        total_read = 0
        chunk_size = 1024 * 1024

        while remaining:
            request_size = min(remaining, chunk_size)
            buffer = ctypes.create_string_buffer(request_size)
            bytes_read = wintypes.DWORD(0)

            ok = kernel32.ReadFile(
                handle, buffer, request_size, ctypes.byref(bytes_read), None
            )
            if not ok:
                error = ctypes.get_last_error()
                raise BlobStoreError(
                    f"ReadFile failed: Windows error {error}"
                )
            if bytes_read.value == 0:
                raise BlobIntegrityError("Unexpected end of blob")
            if bytes_read.value > request_size:
                raise BlobStoreError("ReadFile returned an invalid byte count")

            chunk = buffer.raw[:bytes_read.value]
            digest.update(chunk)

            if collect_data:
                output.extend(chunk)

            total_read += bytes_read.value
            remaining -= bytes_read.value

        after = read_info()

        before_identity = (
            int(before.dwVolumeSerialNumber),
            int(before.nFileIndexHigh),
            int(before.nFileIndexLow),
        )
        after_identity = (
            int(after.dwVolumeSerialNumber),
            int(after.nFileIndexHigh),
            int(after.nFileIndexLow),
        )

        if before_identity != after_identity:
            raise BlobStoreError("Blob identity changed during read")
        if after.dwFileAttributes & (
            FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY
        ):
            raise BlobStoreError("Blob attributes changed during read")
        if after.nNumberOfLinks != 1:
            raise BlobStoreError("Blob hard-link count changed during read")

        after_size = (
            int(after.nFileSizeHigh) << 32
        ) | int(after.nFileSizeLow)

        if after_size != total_read or after_size != int(size.value):
            raise BlobIntegrityError(
                "Blob size changed or read was incomplete"
            )

        if digest.hexdigest() != expected_digest:
            raise BlobIntegrityError("Blob SHA-256 mismatch")

        if collect_data:
            return bytes(output)

        return total_read

    finally:
        kernel32.CloseHandle(handle)

class BlobStore:
    """Content-addressed storage for immutable byte strings.

    Basic path checks only. This is not a complete defense against
    Windows reparse-point or TOCTOU races.
    """

    _HASH_RE = re.compile(r"^[0-9a-f]{64}$")

    def __init__(self, root):
        self.root = Path(root)

        if self.root.is_symlink():
            raise BlobStoreError("blob root must not be a symbolic link")

        self.root.mkdir(parents=True, exist_ok=True)

        if not self.root.is_dir():
            raise BlobStoreError("blob root is not a directory")

        self.blobs_dir = self.root / "blobs"

        if self.blobs_dir.is_symlink():
            raise BlobStoreError("blobs directory must not be a symbolic link")

        self.blobs_dir.mkdir(exist_ok=True)

        if not self.blobs_dir.is_dir():
            raise BlobStoreError("blobs path is not a directory")

    @classmethod
    def _validate_digest(cls, digest):
        if not isinstance(digest, str) or not cls._HASH_RE.fullmatch(digest):
            raise BlobStoreError("digest must be lowercase SHA-256 hex")
        return digest

    def _blob_path(self, digest):
        return self.blobs_dir / self._validate_digest(digest)

    @staticmethod
    def _hash(data):
        return hashlib.sha256(data).hexdigest()

    def put(self, data):
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes")

        if len(data) > MAX_BLOB_SIZE:
            raise BlobStoreError("Blob exceeds the 1 GiB size limit")

        digest = self._hash(data)
        destination = self._blob_path(digest)

        if destination.is_symlink():
            raise BlobStoreError("blob destination is a symbolic link")

        if destination.exists():
            self.verify(digest, expected_size=len(data))
            return digest

        fd = None
        temporary = None

        try:
            fd, temporary_name = tempfile.mkstemp(
                prefix=".blob-",
                suffix=".tmp",
                dir=str(self.blobs_dir),
            )
            temporary = Path(temporary_name)

            with os.fdopen(fd, "wb") as stream:
                fd = None
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            written = temporary.read_bytes()
            if len(written) != len(data) or self._hash(written) != digest:
                raise BlobIntegrityError("temporary blob verification failed")

            try:
                os.rename(temporary, destination)
            except FileExistsError:
                self.verify(digest, expected_size=len(data))

            return digest

        finally:
            if fd is not None:
                os.close(fd)

            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def verify(self, digest, expected_size=None):
        digest = self._validate_digest(digest)

        if expected_size is not None:
            if (
                isinstance(expected_size, bool)
                or not isinstance(expected_size, int)
                or expected_size < 0
            ):
                raise BlobStoreError(
                    "expected_size must be a non-negative integer"
                )
            if expected_size > MAX_BLOB_SIZE:
                raise BlobStoreError(
                    "expected_size exceeds the 1 GiB size limit"
                )

        path = self._blob_path(digest)
        actual_size = _read_blob_windows_handle(
            path, digest, collect_data=False
        )

        if expected_size is not None and actual_size != expected_size:
            raise BlobIntegrityError("Blob size mismatch")

        return True

    def get(self, digest):
        digest = self._validate_digest(digest)
        path = self._blob_path(digest)
        return _read_blob_windows_handle(
            path, digest, collect_data=True
        )



