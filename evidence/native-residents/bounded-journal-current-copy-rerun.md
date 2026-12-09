# Bounded journal study rerun interrupted by missing input

The independent run built both journal layouts from the Steward-approved 9 December export. A read-only Git traversal found 113,067 first-parent commits at the approved head in each. The closed-run export disappeared before the study could read its manifest, so this attempt leaves the independent storage verdict open.

The study ran for 1,040 seconds and exited with status 1 at the missing manifest. Its error handler reported coverage `fail`; the report marks replay and size `unverified`. The commit count checks history reachability. The completed study must still report event-byte parity, replay timings, mailbox coverage, and hot and total bytes.

## Resume the same task

Use the reissued approved export. Copy the bundle and credential-filtered runs into resident-owned scratch outside the source and live store before starting the timed command. Set `APPROVED_COPY` to that working copy and take the foundation, head, and observation window from the Steward's export record. For the original cut, those values are in journal event 113102 and the observation window starts at `2026-12-02T21:56:59+00:00`.

```sh
python3 scripts/bounded_journal_study.py \
  --journal "$APPROVED_COPY/journal.bundle" --anchor "$RECORDED_FOUNDATION" \
  --head "$RECORDED_HEAD" --runs "$APPROVED_COPY/runs" --since "$EARLIER_UTC"
```

The original export declared 10,074 closed runs and zero eligible diagnostic expirations. Its accounting separately identified 943,386,491 bytes of credential-bearing files and 247,490,499 bytes in a retained verification copy. Keep those amounts separate from measured copy totals and use the accounting for the actual cut if the export is refreshed.

| Original input | SHA-256 |
| --- | --- |
| `journal.bundle` | `855df196132131fcf0dffa977732e260f29594553ef173cd12dad0fb69ce7bd5` |
| `runs/manifest.json` | `8c8e4bf5f65114f5c295645854956cc33fe046eff392acaefbb5d6c5ad189b52` |
| `inputs.json` | `e6e028b164eadc3f210a9f909185b2d9dba8609dea502bc807ab519a42ca1e76` |
| `scripts/bounded_journal_study.py` | `8845e4f73942175c8517225dee20049c69e211a8bcca92009c8969b14cd33246` |
