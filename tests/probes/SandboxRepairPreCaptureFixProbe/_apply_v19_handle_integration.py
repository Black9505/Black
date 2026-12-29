import hashlib
import os
import tempfile
from pathlib import Path

sandbox = Path(r"D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe")
candidate = sandbox / "repair_patch_acl_lazy_v19_candidate.py"
backup = sandbox / "repair_patch_acl_lazy_v19_before_handle_integration.py"
helper = sandbox / "_v18_owned_create_handle.py"

expected = "588382bda4b9169c34e208281594cf4766d1a479a216480781e415dd16960edf"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

for path in (candidate, backup, helper):
    if not path.is_file():
        raise RuntimeError(f"Required file missing: {path}")

if digest(candidate) != expected:
    raise RuntimeError("Candidate baseline hash mismatch")

if digest(backup) != expected:
    raise RuntimeError("Backup baseline hash mismatch")

source = candidate.read_text(encoding="utf-8")
helper_source = helper.read_text(encoding="utf-8")

# Extract the already-tested helper implementation without duplicate imports.
helper_marker = "class FILETIME"
if helper_source.count(helper_marker) != 1:
    raise RuntimeError("Unexpected helper module structure")

helper_code = helper_source[helper_source.index(helper_marker):].rstrip()

# 1. Insert the tested Windows handle implementation.
anchor = "SE_FILE_OBJECT = 1\n"
if source.count(anchor) != 1:
    raise RuntimeError("Win32 declaration insertion anchor mismatch")

source = source.replace(
    anchor,
    helper_code + "\n\n\n" + anchor,
    1,
)

# 2. Keep a native handle in each prepared item.
old_item = '''                "applied_identity": None,
                "created_identity": None,
                "created_complete": False,
'''
new_item = '''                "applied_identity": None,
                "created_identity": None,
                "created_handle": None,
                "created_complete": False,
'''
if source.count(old_item) != 1:
    raise RuntimeError("Prepared item structure mismatch")

source = source.replace(old_item, new_item, 1)

# 3. Replace path-based exclusive creation with retained-handle creation.
old_create = '''    @staticmethod
    def _create_exclusive(target: Path, data: bytes, on_created):
        """
        Create a new file without replacing an existing destination.
        Register ownership immediately after exclusive creation so a
        partial write can also be rolled back.
        """
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY

        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY

        fd = os.open(target, flags, 0o600)

        try:
            identity_stat = os.fstat(fd)
            identity = (
                identity_stat.st_dev,
                identity_stat.st_ino,
            )

            on_created(identity)

            with os.fdopen(fd, "wb") as stream:
                fd = -1
                RepairPatch._write_all(stream, data)
                stream.flush()
                os.fsync(stream.fileno())

            return identity

        finally:
            if fd >= 0:
                os.close(fd)
'''
new_create = '''    @staticmethod
    def _create_exclusive(target: Path, data: bytes, on_created):
        """
        Create a new file with CREATE_NEW and retain its exclusive
        native handle until commit or rollback has finished.
        """
        owned = OwnedCreateHandle(target)
        registered = False

        try:
            identity = owned.identity()

            # Registration must happen before the first write.
            on_created(identity, owned)
            registered = True

            owned.write_all(data)
            owned.flush()

            return identity

        except BaseException as primary_error:
            if not registered:
                try:
                    owned.close()
                except BaseException as close_error:
                    if hasattr(primary_error, "add_note"):
                        primary_error.add_note(
                            "Secondary failure closing unregistered "
                            f"created-file handle: {close_error!r}"
                        )
            raise
'''
if source.count(old_create) != 1:
    raise RuntimeError("_create_exclusive source block mismatch")

source = source.replace(old_create, new_create, 1)

# 4. Register both the identity and the live handle.
old_register = '''                    def register_created(identity):
                        item["created_identity"] = identity
                        applied.append(item)
'''
new_register = '''                    def register_created(identity, owned):
                        item["created_identity"] = identity
                        item["created_handle"] = owned
                        applied.append(item)
'''
if source.count(old_register) != 1:
    raise RuntimeError("Created-file registration block mismatch")

source = source.replace(old_register, new_register, 1)

# 5. Remove the success return from inside the rollback-protected try.
old_return = '''            return {
                "success": True,
                "project": root.name,
                "files_changed": len(applied),
                "changed_paths": [
                    item["relative"] for item in applied
                ],
            }

        except BaseException as original_error:
'''
new_return = '''        except BaseException as original_error:
'''
if source.count(old_return) != 1:
    raise RuntimeError("Success return / exception boundary mismatch")

source = source.replace(old_return, new_return, 1)

# 6. Roll back creates using the retained handle only.
old_rollback_prefix = '''                try:
                    self._assert_no_links(target)

                    if item["action"] == "create":
                        if not target.exists():
                            continue

                        current_data, current_identity = (
                            self._file_snapshot(target)
                        )

                        if current_identity != item["created_identity"]:
                            raise PatchApplyError(
                                "Created file identity changed; "
                                "refusing to delete it"
                            )

                        if not item["created_complete"]:
                            raise PatchApplyError(
                                "Created file was not fully committed; "
                                "refusing to delete unverified partial content"
                            )

                        current_hash = hashlib.sha256(
                            current_data
                        ).hexdigest()

                        if current_hash != item["new_hash"]:
                            raise PatchApplyError(
                                "Created file content changed externally; "
                                "refusing to delete it"
                            )

                        target.unlink()

                    else:
'''
new_rollback_prefix = '''                try:
                    if item["action"] == "create":
                        owned = item.get("created_handle")

                        if owned is None:
                            raise PatchApplyError(
                                "Owned create handle is unavailable; "
                                "refusing path-based deletion"
                            )

                        create_rollback_error = None

                        try:
                            current_identity = owned.identity()

                            if current_identity != item["created_identity"]:
                                raise PatchApplyError(
                                    "Created file handle identity changed; "
                                    "refusing to delete it"
                                )

                            if not item["created_complete"]:
                                raise PatchApplyError(
                                    "Created file was not fully committed; "
                                    "partial content was preserved"
                                )

                            current_data = owned.read_all()
                            current_hash = hashlib.sha256(
                                current_data
                            ).hexdigest()

                            if current_hash != item["new_hash"]:
                                raise PatchApplyError(
                                    "Created file content changed; "
                                    "refusing to delete it"
                                )

                            owned.mark_delete()

                        except BaseException as create_error:
                            create_rollback_error = create_error

                        try:
                            owned.close()
                        except BaseException as close_error:
                            rollback_errors.append(
                                f"{item['relative']}: handle close failed: "
                                f"{type(close_error).__name__}: {close_error}"
                            )
                            if not isinstance(close_error, Exception):
                                rollback_interruptions.append(close_error)

                        if create_rollback_error is not None:
                            raise create_rollback_error

                    else:
                        self._assert_no_links(target)
'''
if source.count(old_rollback_prefix) != 1:
    raise RuntimeError("Create rollback block mismatch")

source = source.replace(old_rollback_prefix, new_rollback_prefix, 1)

# 7. Add a post-commit handle-close phase outside the rollback handler.
old_tail = '''            raise PatchApplyError(
                f"Patch failed; rollback completed: {original_error}"
            ) from original_error
'''
new_tail = '''            raise PatchApplyError(
                f"Patch failed; rollback completed: {original_error}"
            ) from original_error

        # The transaction is committed at this point. Handle-close failures
        # must never trigger rollback of already committed project changes.
        close_errors = []
        close_interruptions = []

        for item in prepared:
            owned = item.get("created_handle")
            if owned is None:
                continue

            try:
                owned.close()
            except BaseException as close_error:
                close_errors.append(
                    f"{item['relative']}: "
                    f"{type(close_error).__name__}: {close_error}"
                )
                if not isinstance(close_error, Exception):
                    close_interruptions.append(close_error)

        if close_interruptions:
            interruption = close_interruptions[0]
            details = (
                "Patch was committed; no rollback was attempted. "
                "One or more owned handles could not be closed. "
                + " | ".join(close_errors)
            )
            if hasattr(interruption, "add_note"):
                interruption.add_note(details)
            raise interruption

        if close_errors:
            error = PatchApplyError(
                "Patch committed, but one or more owned handles "
                "could not be closed; no rollback was attempted: "
                + " | ".join(close_errors)
            )
            error.committed = True
            raise error

        return {
            "success": True,
            "project": root.name,
            "files_changed": len(applied),
            "changed_paths": [
                item["relative"] for item in applied
            ],
        }
'''
if source.count(old_tail) != 1:
    raise RuntimeError("apply() tail insertion anchor mismatch")

source = source.replace(old_tail, new_tail, 1)

# Compile before touching the candidate.
compile(source, str(candidate), "exec")

# Atomic replacement of the candidate only.
fd, temp_name = tempfile.mkstemp(
    prefix="_v19_candidate_",
    suffix=".tmp",
    dir=str(sandbox),
)
try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
        stream.write(source)
        stream.flush()
        os.fsync(stream.fileno())

    os.replace(temp_name, candidate)
finally:
    if os.path.exists(temp_name):
        os.unlink(temp_name)

if digest(backup) != expected:
    raise RuntimeError("Backup changed unexpectedly")

print("V19 INTEGRATION PATCH APPLIED")
print("Candidate SHA256:", digest(candidate))
print("Backup SHA256:", digest(backup))
print("Python compilation: PASS")
print("Handle-based create and rollback integration: PASS")
