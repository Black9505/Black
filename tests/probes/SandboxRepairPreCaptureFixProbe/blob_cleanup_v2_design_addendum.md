# Blob Cleanup V2 — Design Addendum A

Phase: V2.2.9-A
Status: DESIGN ONLY
Implementation: NOT STARTED
Supersedes original specification: NO
Automatic startup cleanup: NOT AUTHORIZED

## 1. Purpose

This addendum clarifies directory anchoring, candidate opening,
and Windows share-mode requirements.

It supplements blob_cleanup_v2_design.md.
It does not authorize implementation or production integration.

## 2. Pin and validate the blobs directory

The cleanup implementation must not rely only on a string path
or repeated full-path resolution.

The configured blobs directory must be opened and represented
by a retained Windows directory HANDLE.

The directory HANDLE must be opened with the appropriate directory
flags, including FILE_FLAG_BACKUP_SEMANTICS and
FILE_FLAG_OPEN_REPARSE_POINT.

Validate through GetFileInformationByHandle:
- the object is a directory;
- FILE_ATTRIBUTE_REPARSE_POINT is not set;
- volume serial number is available;
- file identity is available;
- the identity remains stable while the HANDLE is retained.

The implementation must also validate the path components leading
to the configured blobs directory. A reparse point in the relevant
directory chain must cause fail-closed rejection.

Where practical, open each path component relative to an already
validated parent directory HANDLE, rather than repeatedly resolving
an untrusted absolute path.

The final candidate must be opened relative to the retained
blobs-directory HANDLE using a native relative-open mechanism,
such as NtCreateFile with OBJECT_ATTRIBUTES.RootDirectory.

The candidate name passed to the relative open must be a single
validated basename. It must not contain separators, drive prefixes,
"." or ".." components, or alternate stream syntax.

If the implementation cannot establish that the candidate HANDLE
was opened relative to the validated directory HANDLE, it must
not delete the candidate.

## 3. Directory HANDLE lifetime

Retain the validated blobs-directory HANDLE for the entire cleanup
operation.

Do not close it between candidate discovery and candidate opening.

Do not silently reopen the directory by pathname after validation.

If directory identity or required metadata cannot be revalidated,
abort the affected operation without deletion.

The directory HANDLE is an anchor for the tested operation.
It is not a claim of protection against local administrators,
kernel interference, or every filesystem filter driver.

## 4. Explicit Windows share-mode contract

The writer and cleanup implementation must use a coordinated
CreateFileW sharing policy.

### Writer HANDLE

While a temporary blob is being written, the writer must retain
its file HANDLE.

The writer's share mode must permit the intended readers/writers
but must omit FILE_SHARE_DELETE.

For the proposed protocol, the writer should use:
- desired access including the required write access;
- share mode FILE_SHARE_READ | FILE_SHARE_WRITE;
- no FILE_SHARE_DELETE.

The writer must not close this HANDLE before its temporary-file
write and verification phase is complete.

The current BlobStore.put implementation must be separately
reviewed and tested to establish whether it actually follows
this protocol. Do not assume that tempfile.mkstemp or Python
file-object defaults provide this guarantee.

### Cleanup HANDLE

The cleanup process must request DELETE access when opening
the candidate.

Its share mode should be FILE_SHARE_READ | FILE_SHARE_WRITE,
omitting FILE_SHARE_DELETE.

This is intended to provide these compatibility outcomes:
- an active writer that omitted FILE_SHARE_DELETE prevents the
  cleanup open requesting DELETE from succeeding;
- a cleanup HANDLE that omitted FILE_SHARE_DELETE prevents a
  competing cleanup open requesting DELETE from succeeding;
- an incompatible open is classified according to the actual
  Windows error, not guessed from file age.

The exact desired-access and share-mode combination must be
verified on the target Windows version and filesystem.

Do not treat LockFileEx alone as a substitute for this protocol.

## 5. Race and identity rules

After opening the candidate relative to the directory HANDLE:
- inspect the candidate HANDLE, not only its pathname;
- reject directories and reparse points;
- reject link counts other than one;
- record volume serial number and file index;
- retain the candidate HANDLE through final validation and deletion;
- recheck metadata immediately before setting delete disposition.

If the candidate cannot be tied to the validated directory,
or if its identity is unavailable or inconsistent, do not delete it.

Pathname checks may be used as additional policy checks, but never
as a replacement for HANDLE identity and directory-relative opening.

## 6. Required additional tests

### Directory anchoring
- ordinary blobs directory opens and validates;
- a Junction used as blobs_dir is rejected;
- a Junction in a relevant parent component is rejected;
- directory identity remains stable while HANDLE is retained;
- candidate is opened relative to the retained directory HANDLE;
- a candidate name containing separators or traversal syntax is rejected;
- directory rename/replacement attempts are tested while the anchor
  HANDLE is held.

### Share-mode compatibility
- writer HANDLE opened without FILE_SHARE_DELETE;
- cleanup DELETE open fails while writer HANDLE is held;
- writer can continue writing after cleanup is rejected;
- cleanup succeeds after writer closes its HANDLE;
- two cleanup processes race and only one obtains the compatible
  DELETE HANDLE;
- cleanup HANDLE prevents incompatible replacement/deletion opens;
- actual errors are recorded and classified correctly.

### Integration with BlobStore.put
- inspect how the current writer creates and opens its temporary file;
- verify the real writer share mode, not a simulated substitute;
- verify the writer HANDLE lifetime covers the full write phase;
- verify crash exit releases the writer HANDLE;
- verify a crash orphan can later be opened and cleaned safely.

## 7. Acceptance gate

No cleanup implementation may be accepted until both the directory
anchoring protocol and writer/cleanup share-mode protocol pass
independent tests on the target Windows environment.

If the existing BlobStore.put writer does not satisfy the share-mode
contract, treat writer-side changes as a separate candidate and
test them before enabling cleanup.

No startup cleanup call is authorized by this addendum.

## 8. Status

DESIGN ONLY.

This addendum does not modify the original design document.
It does not modify any Python module.
It does not authorize V23 or production integration.
