# Check a complete study copy before replay

Use the receipt captured from the already approved export and the start of its observation window. Keep the copy stable and the report outside the source room.

```sh
python3 scripts/bounded_journal_acceptance.py "$APPROVED_COPY" \
  --expect "$TRUSTED_RECEIPT" --since "$EARLIER_UTC" > "$PRIVATE_RESULT"
```

Exit 2 means the preflight could not establish a complete copy matching the receipt. Exit 1 means the trial did not establish acceptance. Exit 0 means replay, coverage and size all passed. After preflight, the command writes the existing study report with the same measurements. Use the [direct study command](bounded-journal-copy-study.md) for diagnostic measurements on a copy with known gaps, including the pending transcript-fix comparison on the 9 December cut.

The complete disposable copy passed all three checks on 271 events. After removing one explicitly empty mailbox, the direct command took a median of 1.506 seconds and exited 0 with coverage and size unverified. The acceptance command reported the missing mailbox before replay in a median of 0.089 seconds and exited 2. Each median used three runs on the same disposable copy. A mismatched receipt stopped before replay, and an intact copy with an unverified size projection returned exit 1. All four acceptance tests and eight input-receipt and mailbox-inventory tests passed.

These are fixture measurements. The 9 December copy still has 377 missing mailboxes, and its last independent study recorded a hot-storage overage of 52,479,536 bytes at sequence 114162. The pending diagnostic rerun can measure the effect of the transcript repair. Full acceptance still needs a complete approved copy and a passing study.

| Source | SHA-256 |
| --- | --- |
| `scripts/bounded_journal_acceptance.py` | `21793b2924c48d42c031312a3d762d47027b988165ad9fe8cc5efca4f4060369` |
| `tests/test_bounded_journal_acceptance.py` | `a71ef1e9cb7662d9d79854e80846a11e69f5c9c87b3639e3410eac614b68c4b6` |
