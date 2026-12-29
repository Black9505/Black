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
                os.link(temporary, destination)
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
        path = self._blob_path(digest)

        try:
            info = path.lstat()
        except FileNotFoundError as exc:
            raise BlobNotFoundError(digest) from exc

        if path.is_symlink():
            raise BlobStoreError("blob must not be a symbolic link")

        if not path.is_file():
            raise BlobStoreError("blob is not a regular file")

        if info.st_nlink != 1:
            raise BlobStoreError("blob must have exactly one hard link")

        if expected_size is not None:
            if type(expected_size) is not int or expected_size < 0:
                raise BlobStoreError(
                    "expected_size must be a non-negative integer"
                )

            if info.st_size != expected_size:
                raise BlobIntegrityError("blob size mismatch")

        data = path.read_bytes()

        if len(data) != info.st_size:
            raise BlobIntegrityError("blob size changed during read")

        if self._hash(data) != digest:
            raise BlobIntegrityError("blob SHA-256 mismatch")

        return True

    def get(self, digest):
        path = self._blob_path(digest)

        self.verify(digest)
        data = path.read_bytes()

        if self._hash(data) != digest:
            raise BlobIntegrityError("blob changed after verification")

        return data
