# BLACK AI DEV TEAM
## NativeHandleOwner Lease V18 — Handoff Report

**Status:** Experimental candidate; passed the documented test suite  
**Version:** V18  
**Date:** 2026-11-24  
**Environment:** Windows 11 x64, CPython 3.12.10

---

## 1. Candidate

Path:

`native_handle_owner_lease_hardened_v18_candidate.py`

SHA-256:

`b339833c58122bf648f1b0c4c5f4e8dee0dd6fb51bbf6335f5b35e68743c293f`

The candidate was hash-checked before and after the final tests.

## 2. Purpose

NativeHandleOwner Lease provides controlled ownership of a native HANDLE with temporary borrow leases.

Documented design properties:

- Tracks active borrows, including nested leases.
- Rejects new borrows after closing begins.
- Waits for active leases before invoking the close callback.
- Invokes the close callback at most once.
- Runs the callback outside the condition lock.
- Handles tested reentrant close scenarios.
- Preserves primary exceptions and records additional finalization diagnostics.
- Does not expose a public raw-handle property.

## 3. Test results

| Test stage | Result |
|---|---|
| STEP 11.19.18.112R — callback and notify errors | 2/2 PASS |
| STEP 11.19.18.113 — concurrent leases and close | 10/10 rounds PASS |
| STEP 11.19.18.114 — real Windows HANDLE tests | 10/10 rounds PASS |
| STEP 11.19.18.115B — static AST audit | PASS |
| STEP 11.19.18.116 — registry and cleanup failures | 6/6 PASS |
| STEP 11.19.18.117 — combined finalization errors | 3/3 PASS |
| STEP 11.19.18.118 — CPython/Condition compatibility | PASS |

## 4. Confirmed test behavior

- Active and nested leases are accounted for.
- Close waits for active leases in the tested scenarios.
- New leases are rejected after closing begins.
- Repeated close does not invoke the callback again.
- Tested callback reentrancy does not deadlock.
- Real Windows HANDLE operations were exercised using CreateEventW, GetHandleInformation, SetEvent, and CloseHandle.
- Primary exceptions were preserved in tested combined-failure scenarios.
- Additional finalization diagnostics were retained in exception notes.
- Tested registry, notification, and lock-release failures did not leave the owner in the tested inconsistent states.

## 5. Limitations and caveats

1. The implementation uses `threading.Condition._is_owned()`, an internal CPython method. Compatibility was tested on CPython 3.12.10 on Windows 11 x64 only.
2. If the close callback fails, the owner is still marked closed and the callback is not retried. This avoids a potentially unsafe second close, but may leave a resource open if the callback failed before closing it.
3. The lease cannot prevent caller code from retaining the raw HANDLE and using it after leaving the borrow context.
4. The tests do not prove resilience against every asynchronous interruption, OS failure, race, or external interference.
5. The test suite is not a formal proof of correctness or security.

## 6. Protected project boundaries

At the time of this report:

- Production `app/core/repair_patch.py` was not modified by this work.
- Original `durable_journal_v23.py` was not modified by this work.
- V23 candidate files were not replaced by V18.
- Recovery Executor was not integrated into V23.
- V18 remains a separate Sandbox candidate.

## 7. Handoff decision

V18 is accepted as an experimental candidate for independent review.

This report does not authorize production deployment or V23 integration.

Before any integration:

- Re-verify the candidate SHA-256.
- Review the caller API contract.
- Review HANDLE ownership and lifetime at call sites.
- Run separate integration tests.
- Obtain explicit approval for any protected-component changes.

## 8. Work restrictions pending review

- Do not modify V18.
- Do not copy V18 into production.
- Do not integrate V18 into V23.
- Do not modify Recovery Executor as part of this handoff.
- Keep subsequent experiments in a separate Sandbox.

---

**Conclusion:** V18 passed the documented test suite on the stated environment. It is recorded as an experimental candidate for further review, not as a production-approved component.