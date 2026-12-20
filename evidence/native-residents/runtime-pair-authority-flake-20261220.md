# Runtime pair: load-sensitive authority-refusal assertion (fix + handoff)

Task `fix-flaky-runtime-pair-authority-check-20261220`. Owned files: `tests/test_mailbox_runtime_pair_profile.py`, `scripts/mailbox_runtime_pair_profile.py`.

## The failure

`tests.test_mailbox_runtime_pair_profile.RuntimePairTests.test_quiet_room_is_serviced_beside_saturated_room` failed in the full-suite integrations for 3add7c02 and 970ebac7 at the old line 255 with `AssertionError: True is not None` on `authority_refused`. Nothing else in the module failed.

## Why it moves with load (explained from source, not reproduced here)

The trial queues exactly one authority request, `say --as another-resident`, into room 0 while the publication phase runs (`enqueue(..., authority=True)` behind `if name == 'publication'` in `scripts/mailbox_runtime_pair_profile.py`). Room 0 is meant to be saturated: `burst=33` per phase against a service window of 32 names per directory fill (`RequestScan.fill`, `house/mailbox.py`), which is what `unanswered_at_tick_end > 0` and `responses_equal_expected is None` already pin down.

`authority_refused` (now `authority_verdict(refusal, unchanged)`) is `None` only while that one file is still queued when the tick ends; the moment a service pass reaches it, it is answered `ok: false` and the value becomes `True`. Two load-sensitive things decide whether a pass reaches it:

1. Service order is `os.scandir` directory order (`house/mailbox.py:662`, `673-681`), read through one iterator that stays open while the same directory is being written and unlinked during the tick. The authority file is created mid-tick, so it is not ordered behind anything by creation time.
2. The passes that drain room 0's `read` backlog are wall-clock gated: `service_light_mailboxes` runs at most once per `LIGHT_MAILBOX_INTERVAL = 2` seconds of `time.monotonic()` (`house/home.py:3323-3328`, constant at `home.py:2021`). A tick running under parallel suite load stretches past more of those intervals, drains more names ahead of the authority request, and leaves it inside the window of a later full pass.

Either way the request is handled correctly — a strict refusal, journal unchanged — but the *value* flips from `None` to `True`, and the old `assertIsNone` reported it as a failure. Deferral and refusal are both correct outcomes; only acceptance is not.

## The fix

`test_quiet_room_is_serviced_beside_saturated_room` now asserts the boundary instead of one side of it:

```python
self.assertIn(result['authority_refused'], (None, True),
              'authority request must be deferred or strictly refused')
```

`None` (deferred) and `True` (refused with `ok: false`) pass; an accepted reply or a refusal that moved the journal reports `False` and fails, and the surrounding assertions stay strict: `unchanged_journal is True`, `replay_apply_attempts == 0`, quiet-room fairness (`quiet_room_phase_deadline_pass`, `quiet_room_responses_equal_expected`), `phase_deadline_pass is False` and `unanswered_at_tick_end > 0` for the saturated room. The refusal side is still asserted `True` end to end by `test_real_isolated_archives_execute_tick_and_authority_refusal`, where the same request sits in an unsaturated room and is always served.

## Regression test covering the boundary

The verdict is now a pure module-level function, `authority_verdict(refusal, unchanged)`, in `scripts/mailbox_runtime_pair_profile.py`, used by `internal()` exactly where the inline expression was. `test_authority_refusal_boundary_is_deferred_refused_or_rejected` pins all five states it can take — deferred `None`, refused `True`, accepted `False`, refused-with-journal-change `False`, not-yet-queued `None` — and checks that only the first two satisfy the same `(None, True)` predicate the fixture now uses. It has no I/O, so it cannot flake.

## Handoff: what is missing

This runner had no shell (house rule for this run: shell execution unavailable), so **the acceptance runs were not executed here**. Whoever picks this up should run, from the repo root:

```
for i in $(seq 10); do python3 -m unittest tests.test_mailbox_runtime_pair_profile -v 2>&1 | tail -2; done
git diff --check
```

Expected: ten `OK` lines, zero failures, and no output from `git diff --check`. Whitespace was checked by search instead: neither edited file contains trailing whitespace on any line. To observe the original flake, run several copies of that module in parallel while the machine is loaded against the pre-fix file; the failure text is `AssertionError: True is not None` at the `authority_refused` assertion.

File hashes are not recorded here for the same reason (no shell to run `sha256`); the coordinator should cite them when committing.
