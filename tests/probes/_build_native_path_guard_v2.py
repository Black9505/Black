from pathlib import Path
import hashlib
import py_compile
import sys

source = Path(sys.argv[1])
target = Path(sys.argv[2])

original = source.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global code
    count = code.count(old)
    if count != 1:
        raise RuntimeError(
            f"{label}: expected exactly 1 match, got {count}"
        )
    code = code.replace(old, new, 1)

code = original

replace_once(
    "import ctypes\n",
    "import ctypes\nimport threading\n",
    "threading import"
)

replace_once(
    "    def __init__(self, handle, link_count):\n"
    "        self.handle = handle\n"
    "        self.link_count = link_count\n\n"
    "    def close(self):\n"
    "        close_handle(self.handle)\n",
    "    def __init__(self, handle, link_count):\n"
    "        self.handle = handle\n"
    "        self.link_count = link_count\n"
    "        self._lock = threading.Lock()\n\n"
    "    def close(self):\n"
    "        with self._lock:\n"
    "            close_handle(self.handle)\n",
    "GuardedFile synchronization"
)

replace_once(
    "        self._handles = []\n"
    "        self._closed = False\n",
    "        self._handles = []\n"
    "        self._closed = False\n"
    "        self._cleanup_failed = False\n"
    "        self._lock = threading.RLock()\n",
    "NativePathGuard state"
)

replace_once(
    "    def _ensure_open(self):\n"
    "        if self._closed:\n"
    "            raise RuntimeError(\"NativePathGuard is closed\")\n",
    "    def _ensure_open(self):\n"
    "        if self._closed:\n"
    "            raise RuntimeError(\"NativePathGuard is closed\")\n"
    "        if self._cleanup_failed:\n"
    "            raise RuntimeError(\n"
    "                \"NativePathGuard cleanup is incomplete; retry close()\"\n"
    "            )\n",
    "cleanup state guard"
)

replace_once(
    "    def open_file(self, relative_path):\n",
    "    def open_file(self, relative_path):\n"
    "        with self._lock:\n"
    "            self._ensure_open()\n"
    "            return self._open_file_locked(relative_path)\n\n"
    "    def _open_file_locked(self, relative_path):\n",
    "open_file synchronization"
)

replace_once(
    "    def close(self):\n"
    "        if self._closed:\n"
    "            return\n\n"
    "        errors = []\n\n"
    "        for handle in reversed(self._handles):\n"
    "            try:\n"
    "                close_handle(handle)\n"
    "            except Exception as exc:\n"
    "                errors.append(str(exc))\n\n"
    "        self._handles.clear()\n"
    "        self._closed = True\n\n"
    "        if errors:\n"
    "            raise RuntimeError(\n"
    "                \"Handle cleanup failed: \" + \"; \".join(errors)\n"
    "            )\n",
    "    def close(self):\n"
    "        with self._lock:\n"
    "            return self._close_locked()\n\n"
    "    def _close_locked(self):\n"
    "        if self._closed:\n"
    "            return\n\n"
    "        errors = []\n"
    "        failed_handles = []\n\n"
    "        for handle in reversed(self._handles):\n"
    "            try:\n"
    "                close_handle(handle)\n"
    "            except Exception as exc:\n"
    "                errors.append(str(exc))\n"
    "                failed_handles.append(handle)\n\n"
    "        self._handles = list(reversed(failed_handles))\n\n"
    "        if errors:\n"
    "            self._cleanup_failed = True\n"
    "            raise RuntimeError(\n"
    "                \"Handle cleanup failed; handles retained for retry: \"\n"
    "                + \"; \".join(errors)\n"
    "            )\n\n"
    "        self._cleanup_failed = False\n"
    "        self._closed = True\n",
    "retryable close"
)

replace_once(
    "    def __enter__(self):\n"
    "        self._ensure_open()\n"
    "        return self\n",
    "    def __enter__(self):\n"
    "        with self._lock:\n"
    "            self._ensure_open()\n"
    "            return self\n",
    "context manager synchronization"
)

target.write_text(code, encoding="utf-8", newline="\n")

py_compile.compile(str(target), doraise=True)

print("V2_CREATED: PASS")
print(f"V2_SIZE: {target.stat().st_size}")
print(f"V2_SHA256: {hashlib.sha256(target.read_bytes()).hexdigest()}")
print("PYTHON_COMPILE: PASS")
print(f"ORIGINAL_SHA256: {hashlib.sha256(source.read_bytes()).hexdigest()}")