# Forgery proof for verification receipts (sequence 144769)

## Finding

Sequence 144769 rejected run `723228572cb24e06a7b0a8cde63594d4`: the keyed
trial shared `verification.key` with candidate code, because the candidate
sandbox (`house/test_sandbox.py`) denies writes but allows file reads by
default. A candidate could read the key and forge a passing receipt.

Merged `ca409c03` ("Keep verification receipt reuse within trusted review",
2026-12-15) removed keyed signing entirely and asserts in
`tests/test_verification_receipts.py` that no `verification.key` exists
under private state. Trust now comes from the journal integration digest
(`trusted_digest` from the accepted integration record) combined with
reviewer-recomputed body fields. Receipt files live in
`private/<run>/verification.json` and `verification.output`, which candidate
writes cannot reach: the sandbox allows writes only inside the candidate
checkout and scratch.

## Proof added (this task)

`tests/test_verification_receipts.py` — `ForgeryProofTests`:

1. `test_candidate_sandbox_cannot_write_private_receipt_state` — candidate
   sandbox code attempts to write forged `verification.json`,
   `verification.output`, and `integration.json` under private run state;
   every write is refused and the sealed bytes are unchanged.
2. `test_forged_room_files_do_not_change_reviewer_decision` — forged receipt
   files placed inside the candidate room (the one place a candidate may
   write) do not affect `reviewer_decision`; the decision with and without
   the forgeries is the same `reuse` from the private receipt.
3. `test_forged_private_receipt_falls_back_without_spot_check` — a mismatched
   receipt in private run state (both `output_sha256` and `input_digest`
   forgery variants) falls back to full-check and runs no spot check.

`tests/test_test_sandbox.py`:

4. `test_candidate_cannot_write_verification_receipt_state` — sandbox
   contract test naming the receipt state files explicitly.

## Verification

In this private room the macOS sandbox cannot apply (an outer sandbox
refuses `sandbox_apply` / `ps`), so all `test_sandbox`-based tests —
pre-existing ones included, e.g. `test_writes_and_network_are_fenced_even_through_symlink`
— error identically here with `PermissionError: Operation not permitted: 'ps'`.
The two sandbox-level proofs above follow the same harness and run in the
coordinator environment.

The sandbox-free proofs pass in this room:

```text
$ python3 -m unittest tests.test_verification_receipts.ForgeryProofTests -v
test_candidate_sandbox_cannot_write_private_receipt_state ... ERROR (ps denied by outer sandbox, same as pre-existing sandbox tests)
test_forged_private_receipt_falls_back_without_spot_check ... ok
test_forged_room_files_do_not_change_reviewer_decision ... ok

$ python3 -m unittest tests.test_verification_receipts -v
Ran 19 tests in 4.139s
FAILED (errors=1)  # only the sandbox-level test, same environment cause
```

Full suites (`tests.test_verification_receipts`, `tests.test_test_sandbox`)
run before finish; sandbox errors listed as pre-existing environment failures,
not regressions. No production code changed: the sandbox profile already
denies writes outside the candidate checkout and scratch, so no forgery gap
was found in `house/test_sandbox.py`. The receipt format and signing model
are untouched, and no existing test was weakened. Spot-check derivation
remains open separately as `verification-receipts-cheap-spot-check-20261216`.
