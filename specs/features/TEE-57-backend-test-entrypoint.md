# TEE-57 Backend test entry point

## References and scope

Necessary two-line development-tool adjustment under the user's incidental-fix allowance.
Parent checkpoint: `tee-58/1-messaging-contact-search`. No application behavior changes.

## Acceptance criteria

- The backend gate executes the same locked pytest installation with `uv run --frozen python
  -m pytest -q`, rather than the separately generated pytest executable launcher.
- Preserve pytest exit status, failure propagation, all other checks and their order.
- Update the existing command-order regression expectation. Its POSIX-only harness remains
  explicitly skipped on Windows; use the actual full gate to verify Windows execution.
- No Windows security-policy edits, dependency changes or removal of test/gate steps.

## Test evidence and checkpoint

1. `tee-57/9-backend-test-entrypoint` (logic): command and existing regression expectation.

Before: full gate reaches pytest, then Windows rejects the pytest executable launcher (4551).
The normal project interpreter successfully executes `python -m pytest` for 72 targeted tests.
After: run the unchanged `npm run gate` entry point to completion, including the full backend suite.
G2 is not applicable because there is no UI change. G3 requires independent reviews.
