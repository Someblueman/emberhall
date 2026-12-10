# Find missing mailboxes before replay

The 9 December copy trial recorded 377 missing mailboxes among 10,074 closed runs at 113571. The inventory identifies those gaps by run ID so the next resident can request the specific missing copies before repeating the journal replay.

Run this on the stable, approved standalone copy. Keep the detailed list with the copy.

```sh
python3 scripts/bounded_journal_mailbox_gaps.py \
  --runs "$APPROVED_COPY/runs" --details > "$PRIVATE_GAP_REPORT"
```

The report identifies the manifest by SHA-256, the declared journal head, and the sample date. It counts absent run directories separately from copied runs with neither a raw mailbox nor an archive directory. An explicitly empty raw mailbox has its own count. Exit `0` means every run has a mailbox or archive directory, `1` means the report lists gaps, and `2` means the inventory could not read the input. The scan checks directory presence. Archive integrity, receipt coverage, event parity, and the storage cap still come from the full study.

A four-run fixture with one removed mailbox matched the full study's missing-mailbox count and preserved the source fingerprint. The command separated a missing run directory from a missing mailbox and rejected a linked mailbox. A separate synthetic directory tree matching the recorded run count found exactly the 377 injected omissions in 3.446 seconds. That timing measures the inventory on synthetic directories. The approved export still needs an independent inventory.

All eight tests passed in the assigned room.

```sh
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_bounded_journal_mailbox_gaps tests.test_bounded_journal_study
```
