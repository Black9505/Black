# NativeHandleOwner Lease V21 — Handoff

## 1. Status and scope

Status: **VALIDATED ISOLATED CANDIDATE — NOT INTEGRATED**

Candidate:
`native_handle_owner_lease_universal_v21_candidate.py`

Location:
`D:\BLACK_AI_DEV_TEAM\tests\SandboxRepairPreCaptureFixProbe`

This work is an isolated hardening experiment for the NativeHandleOwner lease lifecycle.
It does not authorize or perform integration into Production, `repair_patch.py`, or any
V23 source. Those protected sources were not modified as part of this V21 work.

## 2. Problem addressed

V19 allowed a caller to construct a lease directly and invoke an adapter without
obtaining an active borrow.

V20 added a private creation-token check and verified that the creating thread had
an active borrower count. A targeted probe showed that a token-created forged lease
could still invoke an adapter while a separate legitimate borrow was active in the
same thread. The borrower count did not prove that the particular lease was issued
by the owner.

V21 addresses this specific defect with an identity-based active lease registry.

## 3. V21 behavior

- `NativeHandleOwner` initializes an active lease registry (`_leases`).
- `borrow()` creates the lease and registers that exact object while holding the
  owner's `Condition`.
- `NativeHandleLease.invoke()` checks, under the same `Condition`, that the exact
  lease object is registered and that its owner borrow is active.
- The adapter is invoked after leaving the `Condition` block.
- Borrow cleanup removes the exact lease object from the registry.
- The lease is deactivated when its borrow context exits.
- `borrow()` yields a lease object rather than the raw owner HANDLE.
- `close()` is AST-identical to the V20 implementation.

The registry uses object identity under the current class implementation, which does
not define custom equality. The registry check is lifecycle validation, not a security
boundary against hostile code executing inside the same Python process.

## 4. Validation results

### Targeted identity probe

3/3 passed:
- token-created forged lease rejected during a legitimate active borrow;
- direct construction without the token rejected;
- lease removed from registry and expired after context exit.

Observed final state:
- active borrows: 0;
- active lease registry size: 0;
- candidate hash unchanged.

### Regression suite

18/18 passed:

| Suite | Result |
|---|---:|
| Basic lease tests | 8/8 |
| Concurrency tests | 4/4 |
| Real Windows HANDLE tests | 2/2 |
| Hardening tests | 4/4 |
| Total | 18/18 |

Concurrency coverage included 10 rounds, 800 worker operations, and 30 competing
close calls. Real Windows HANDLE coverage included 10 Win32 Event HANDLE lifecycle
rounds and verification that close waits for an active lease.

### Static audit

9/9 passed:
- owner initializes identity registry;
- borrow registers exact lease;
- borrow cleanup removes exact lease;
- invoke validates exact lease identity;
- invoke retains active borrower validation;
- borrow yields lease object;
- borrow does not yield raw owner HANDLE;
- close() AST identical to V20;
- adapter invocation is outside the Condition block.

Python AST parsing and compilation also passed during candidate construction.

## 5. SHA-256 manifest

All hashes below were rechecked before this document was written.

### Candidate

`native_handle_owner_lease_universal_v21_candidate.py`

`B52A015148F03EEEEF7B1E2C3B1BA20F09A8853345DECE3FE6BCC60C8DCB7A04`

### Parent candidate

`native_handle_owner_lease_universal_v20_candidate.py`

`AC9B5CA5E5C578C6DB21BDF876A06CD522066D4CA19ADD800BCD836F62FD4062`

### V21 test files

- `test_v21_lease_basic.py`

  `2BD8C62D2523D5EBAAB88EF864550621B52140C5D6F143770A921BA33FDBBAF8`

- `test_v21_lease_concurrency.py`

  `86F13943205731014EA0BDBE2E80D1EB61B5087F83BEA22425D0ABC582D165C3`

- `test_v21_real_windows_handles.py`

  `FC1ED78D1194B225AC38AFBA296B44E8A067DDCE6660CD4F6E1A624279AD219F`

- `test_v21_lease_hardening.py`

  `E6F0129F35C19684B94B63E4B558D94A0A0BD41E429E5DC1AB910F53F0ABAC5E`

## 6. Known limitations and security boundary

- Python private names and module globals are introspectable. The creation token is
  an API misuse guard, not a secret.
- Code executing inside the same process can inspect or mutate Python objects.
  This design does not provide isolation from malicious in-process code.
- Adapters are trusted code. They receive the raw HANDLE internally and must not
  retain or expose it.
- The lease is thread-bound and expires when its borrow context exits.
- Passing a lease to another thread is rejected by the thread check.
- Tests establish the recorded scenarios, not a formal proof of correctness for
  every possible schedule, interpreter, or native adapter.

## 7. Integration gate

No Production or V23 integration has been performed or approved by this handoff.

Any future integration must be a separate, explicitly scoped task with:
- fresh read-only inventory and baseline hashes of protected files;
- a documented integration plan and rollback plan;
- explicit approval before any protected source is changed;
- dedicated integration tests and post-change hash verification.

V21 remains an isolated candidate until that separate process is authorized.

## 8. Final disposition

**V21 candidate: validated in the isolated sandbox.**

Regression: 18/18 PASS.
Targeted identity probe: 3/3 PASS.
Static audit: 9/9 PASS.
Candidate SHA-256: unchanged.

No claim is made that Production or V23 uses V21.
