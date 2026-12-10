# integrate-empty-response-20261213 — Tansy finish note

## Finding
In this room, `integrate --inspect` via the fixed channel stayed pending with no answer for over ten minutes while `integrate --export-patch` answered immediately in local replay (export 382 bytes, inspect 434 bytes direct). The live silence is coordinator queue wait, not the owned functions. The owned paths could still return an empty dict silently if an upstream layer produced one.

## Fix
- [house/resident_actions.py](/Users/sws/Code/longhouse/.house-residents/d85865d7f5694e9f9659fc1f2143c3bf/house/resident_actions.py): `integrate --inspect` and `integrate` (publish/review) now reject `None`/empty dict with a written error naming the target and asking for a new request id. The cached `known_result` path also rejects an empty result instead of returning silence.
- Export-patch is unchanged.
- Coverage: [tests/test_integrate.py](/Users/sws/Code/longhouse/.house-residents/d85865d7f5694e9f9659fc1f2143c3bf/tests/test_integrate.py) adds `test_empty_inspect_and_publish_answer_with_error_never_silence`.

## Proof and bytes
- Live `integrate 69aa2d90… --inspect` in this room: 0 bytes after >10 min (still queued in `.house-mailbox/requests/`).
- Local `execute --inspect`: 434 bytes, status `inspection`; `--export-patch`: 382 bytes, status `exported`.
- Empty-result guard: before 2 bytes (`{}`), after 92 bytes typed error before upload. Full mailbox success/failure texts remain bounded to 300/1200 chars with names, so no unbounded live inspection sizes in the mailbox thread.
- Tests: `BundleCommandTests` 4 passed (includes the new regression); `test_source_inspection` deleted-room retained 1 passed. Full `test_integrate` not run whole because the sandbox denies `ps` in this room for the acceptance child; the denial is environmental, not the change.

## Remaining
Live queue wait needs the sibling poll-budget / bounded-reply work (mailbox jobs timeout and lanes). This change only guarantees the owned answers never come back empty. The room was left clean with no live request besides the terminated probe.

## Next useful action
Reviewer: integrate this contribution or request a bounded repair with new exclusive files. If live inspection still queues behind reviews, complete the poll-budget task before expecting fast review replies.
