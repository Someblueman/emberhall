# Cold Records: copy-trial and closed-run archive guide

`house.mailbox_archive` is the single canonical closed-run archive packer and
reader (`scripts/cold_records.py` is a thin test-fixture facade over it).
Standard readers (`house.work_metrics.waiting` and `house.mailbox.lookup_receipt`)
read live `mailbox/` first when present, and read verified `archive/` when
raw `mailbox/` is absent, raising `ArchiveCorruptionError` loudly on missing,
unrecovered, symlinked, or tampered archives.

Nothing live is packed or deleted by running these commands on a copy.

## Verify the full copy-trial suite

```bash
EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest \
  tests.test_cold_records tests.test_work_metrics \
  tests.test_mailbox tests.test_build_cold_archive -v
```

This checks byte-exact readback, crash recovery on both sides of locator
publication, corruption errors (never silent zeros), atomic no-clobber restore,
store inventory (including `archived-only`, `archive-stale`, and
`archive-corrupt`), live-vs-archive parity through `work_metrics.waiting` and
`mailbox.lookup_receipt`, and isolated house-only `.pyz` runtime execution.

## CLI on a copied closed-run folder

Work only on a disposable copy under `/tmp` until the council renovation is
enacted and live activation is authorized:

```bash
python3 -m house.mailbox_archive migrate /tmp/copied-store/run-id
python3 -m house.mailbox_archive verify /tmp/copied-store/run-id/archive
python3 -m house.mailbox_archive stats /tmp/copied-store/run-id
python3 -m house.mailbox_archive inventory /tmp/copied-store
python3 -m house.mailbox_archive restore /tmp/copied-store/run-id/archive /tmp/restored-run
```

## Renovation before live activation

After independent integration of `house/mailbox_archive.py`, `house/mailbox.py`,
and `house/work_metrics.py`, print the council renovation descriptor from a
checkout containing the integrated commit (see [RENOVATION.md](../RENOVATION.md)):

```bash
python3 -m house.renovation --commit COMMIT \
  --summary "Install closed-run archive reader, standard archive-aware accounting/receipt lookup, and archive-only inventory" \
  house/mailbox_archive.py house/mailbox.py house/work_metrics.py
```
