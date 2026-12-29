# Blob Cleanup V2 — Design Specification

Status: DESIGN ONLY
Phase: V2.2.9
Implementation: NOT STARTED
Automatic startup cleanup: FORBIDDEN until separately audited

## 1. Scope

Design a conservative cleanup operation for abandoned temporary files
created by BlobStore.put().

Only files matching `.blob-*.tmp` directly inside the configured
blobs directory may be considered.

Published content-addressed blobs must never be cleanup candidates.

This specification does not authorize changes to:
- production repair_patch.py;
- original V23 journal;
- V23 integration candidates;
- existing Blob Store baseline or candidates.

Implementation must be developed as a separate sandbox candidate.

## 2. Fail-closed policy

Any uncertainty means SKIP or ERROR, never forced deletion.

The cleanup operation must not:
- follow reparse points;
- delete directories;
- delete hard-linked files;
- delete active writer files;
- delete files outside the configured blobs directory;
- delete published SHA-256 blobs;
- fall back to path-based deletion after HANDLE validation fails.

No broad wildcard deletion is permitted.

## 3. Candidate discovery

Candidate names must match exactly:

    .blob-*.tmp

Candidates must be direct children of blobs_dir.

Discovery is only a hint. A discovered pathname is not trusted until
the object is opened and validated through a Windows HANDLE.

A candidate disappearing between discovery and opening is not fatal.
Record it as SKIPPED_MISSING and continue.

## 4. HANDLE validation

Open candidates using Windows CreateFileW.

Required properties:
- open the reparse point itself, not its target;
- request the access needed for HANDLE-based deletion;
- omit FILE_SHARE_DELETE so incompatible deletion/open operations
  are denied while the HANDLE remains open;
- use a sharing policy that does not permit unsafe replacement;
- use appropriate flags for ordinary files.

Inspect metadata using GetFileInformationByHandle.

Reject:
- FILE_ATTRIBUTE_DIRECTORY;
- FILE_ATTRIBUTE_REPARSE_POINT;
- link count other than exactly one;
- invalid or unavailable file identity;
- unexpected file type;
- file identity or metadata that changes during validation.

Record volume serial number, file index, link count, attributes,
and file size.

The implementation must not rely solely on Path.is_file(),
Path.is_symlink(), lstat(), or pathname checks.

## 5. Active writer protection

An active writer should retain an incompatible HANDLE while writing
its temporary file.

Cleanup must not delete a file when opening it with the required
sharing policy fails due to a sharing violation or lock conflict.

Classify such a candidate as SKIPPED_ACTIVE.

Do not infer that a file is abandoned merely because it is old.

Do not use age alone as authorization for deletion.

## 6. Final validation and deletion

Immediately before deletion:
- revalidate HANDLE metadata;
- verify the object is still an ordinary file;
- verify link count is exactly one;
- verify volume serial and file index remain unchanged;
- verify the candidate still satisfies the temporary filename policy;
- ensure the HANDLE refers to the object opened for validation.

Delete through SetFileInformationByHandle using
FILE_DISPOSITION_INFO or a separately audited equivalent.

Do not use Path.unlink(), os.remove(), or DeleteFileW as a fallback
for a candidate that failed HANDLE validation.

If deletion is denied, report the error and continue with other
candidates.

## 7. Concurrency

Multiple cleanup processes may run concurrently.

Expected behavior:
- at most one cleaner deletes a given candidate;
- another cleaner may observe that the file is already missing;
- active writer files remain untouched;
- published blobs remain untouched;
- unrelated files remain untouched.

A race-related missing-file result is not a fatal batch error.

## 8. Result model

Each candidate must produce exactly one result classification:

- DELETED
- SKIPPED_ACTIVE
- SKIPPED_MISSING
- SKIPPED_INVALID
- ERROR

The batch result should include:
- candidates discovered;
- deleted count;
- skipped active count;
- skipped missing count;
- skipped invalid count;
- error count;
- per-candidate diagnostic details.

Do not silently swallow unexpected exceptions.

Cleanup should continue after an individual candidate fails, while
preserving enough diagnostic information for later review.

## 9. Required tests before acceptance

### Functional
- one valid orphan is deleted;
- published SHA-256 blob is preserved;
- unrelated `.tmp` file is preserved;
- directory matching the pattern is rejected;
- Junction matching the pattern is rejected;
- hard-linked candidate is rejected;
- missing candidate is handled safely.

### Active writer
- active writer holds a restrictive HANDLE;
- cleanup skips the active file;
- file remains readable by the writer;
- cleanup succeeds after the writer closes its HANDLE.

### Concurrency
- two cleaners race to delete one orphan;
- exactly one deletion succeeds;
- the other reports missing or already handled;
- two cleaners cannot damage published blobs.

### Failure injection
- access denied;
- sharing violation;
- file disappears after discovery;
- file replaced between discovery and open;
- directory passed as candidate;
- reparse point passed as candidate;
- hard link passed as candidate;
- HANDLE metadata query failure;
- deletion disposition failure;
- one candidate fails while later candidates are still processed.

### Integrity
- all published blob contents remain unchanged;
- unrelated files remain unchanged;
- no candidate outside blobs_dir is touched;
- no path-based deletion fallback exists;
- no automatic startup cleanup is introduced.

## 10. Acceptance gates

The cleanup implementation must pass:
1. static source audit;
2. functional tests;
3. active-writer tests;
4. multiprocess concurrency tests;
5. failure-injection tests;
6. protected-file hash audit;
7. independent source review.

A passing diagnostic experiment is not equivalent to a passing
implementation audit.

## 11. Explicit limitations

This design does not claim absolute protection against:
- local administrators or kernel-level interference;
- every filesystem or filter-driver behavior;
- every possible Windows reparse-point type;
- arbitrary power-loss scenarios;
- all possible filesystem races.

Any implementation must state its tested Windows version,
filesystem, Python version, and test coverage.

## 12. Current status

DESIGN ONLY.

No cleanup function exists in the current Blob Store candidate.
No startup cleanup call is authorized.
No production or V23 integration is authorized by this document.
