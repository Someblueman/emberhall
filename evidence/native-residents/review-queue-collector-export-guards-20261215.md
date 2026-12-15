# Bind retained timing to the serving coordinator

The review at 140963 reached the old exporter with 20 retained runs from a
different coordinator. The repaired command returned `indeterminate` before
the receipt reader was called for both a different PID and a reused PID with
a different start time. It also stopped before receipt access on either
process observation's failure, a restart or archive mismatch during preflight,
and a public, symlinked or newly public destination. A bad chunk digest, a
failed journal read and a short finish window also stopped the export.

The successful disposable fixture reopened a comparison manifest with 20
non-review runs and 20 real archived pickup receipts. It used fixture journal
data, run-start depths and process observations. The review queue suite passed
118 tests and all seven export tests passed again after the final edits.

## Export on the trusted host

Run from the reviewed source checkout while the coordinator that produced the
chunks is still serving. Use the PID and absolute paths from the supervisor's
launch, the archive digest from the verified installation, and the chunk
digests recorded at retention. Supply the coordinator's finished-run mailbox
parent and an existing private output directory, such as mode `0700`, under a
host-controlled path. Repeat `--chunk` for every retained chunk in tick order.

```sh
python3 -m scripts.review_queue_collect_export \
  --repo "$launch_repo" --pid "$supervisor_pid" --python "$launch_python" \
  --entry "$launch_archive" --archive-sha256 "$installation_sha256" \
  --window "$journal_bounds" --ticks "$retained_tick_bounds" \
  --chunk "$first_chunk" "$first_chunk_sha256" \
  --chunk "$second_chunk" "$second_chunk_sha256" \
  --private-dir "$mailbox_parent" --destination "$export_directory" \
  --source "$capture_reference"
```

Both bounds use inclusive `FIRST:LAST` syntax. The command reports the selected
finish window and manifest path on success. An indeterminate result exits 2
and includes the reason. Keep the manifest and its witness on the trusted
host. A restart requires a new window from the serving process.

The process check makes it possible to compare review costs without accepting
old measurements from a coordinator that happens to run the same archive.
Independent source review and both live exports remain pending. The fixture
establishes no live speed or safety result.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_collect_export.py` | `14a1ea4255b9eed1a1a6d4157ea3540091532eb4a1b7da93af20cff61bfae86b` |
| `tests/test_review_queue_collect_export.py` | `9a84036e341a7879bf17b5389641d3014275a964a8d9ea21a4cb7429ecd24e5c` |
