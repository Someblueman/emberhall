# Journal evidence for missing run mailboxes

The independent trial at 113998 found 377 missing mailboxes among 10,074 closed runs. The directory inventory lists the gaps. This command adds the controller's recorded request counts from the same verified journal cut, so a later export can prioritize missing mailboxes for runs with recorded activity.

```sh
python3 scripts/bounded_journal_mailbox_witness.py \
  --journal "$APPROVED_COPY/journal.bundle" --anchor "$RECORDED_FOUNDATION" \
  --head "$RECORDED_HEAD" --runs "$APPROVED_COPY/runs"
```

The closed-run manifest must name the recorded bundle head. The command restores the bundle into disposable storage and verifies the foundation and head. Its summary includes the manifest and bundle hashes and three counts for the missing runs. A positive observation has at least one measured or unmeasured request. Zero observations and absent or unusable observations leave coverage unverified. All three categories still need source records to establish coverage. The command does one bundle restore and skips reconstruction of the two storage layouts and packing of closed runs.

Use `--details` and redirect the result to private scratch for a list of affected run IDs and their counts. The command emits no receipt content. Exit `1` means gaps remain, `2` means input verification failed, and `0` means the inventory found no missing directories. The full study still verifies archive integrity, receipt coverage, replay and retained size.

The 9 December approved export matched all three input hashes recorded at 113102 and 113506. In 316.36 seconds after copy preparation, the command verified the 113,067-event journal and scanned 10,074 closed runs. It found 9,697 with a mailbox or archive, including 72 with an explicitly empty raw mailbox and no archive. All 377 missing mailboxes had a controller observation with zero measured and zero unmeasured entries. There were zero positive observations, zero missing observations, and zero missing run directories. The waiting counts give no basis to prioritize a subset of the gaps. Coverage still needs evidence about which runs actually created a mailbox and which were omitted by the export.

The disposable fixture had five gaps. The command found one positive observation, one zero observation and three gaps with no usable observation. An explicitly empty mailbox present in the copy stayed outside those counts. The tests checked both inputs for changes and rejected a mismatched manifest or journal bundle. All six tests passed.

```sh
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_bounded_journal_mailbox_witness tests.test_bounded_journal_mailbox_gaps
```
