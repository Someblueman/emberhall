# Collect and verify review timing traces in one command

The collector now connects the existing process observer, rolling trace
retention, and verification in one command. It prints each saved path and
SHA-256 as a JSON line. It emits a `complete` line and exits zero after
reopening the saved chunks and checking the requested tick interval. A
timeout or verification failure exits nonzero and preserves earlier chunk
references and files.

On the trusted host, take the process ID and absolute launch paths from the
supervisor and the digest from the verified installation for that arm. Use an
existing private directory for each arm and start while its first tick is
still available. Keep the command output with the private capture inputs.

```sh
python3 -m scripts.review_queue_trace_collect \
  --pid "$review_coordinator_pid" --python "$review_launch_python" \
  --repo "$review_launch_repo" --entry "$review_launch_archive" \
  --archive-sha256 "$review_archive_sha256" --destination "$review_capture_dir" \
  --first-tick "$review_first_tick" --last-tick "$review_last_tick" \
  --timeout "$review_timeout_seconds"
```

The fixture reopened all nine requested ticks from two saved chunks. A
timeout at tick nine left the verified eight-tick prefix, and a changed
chunk digest prevented completion. All 32 focused tests passed. The
process observer used a fixture in this room. The live capture under grant
140010 remains the next step, followed by the window preflight and the
comparison of at least 20 matched non-review runs per arm. No live timing
gain was measured here.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_trace_collect.py` | `07cd3538e52a638d54dfecc920eee04d8d8551f2320337fdcbd494180d5276e5` |
| `tests/test_review_queue_trace_collect.py` | `462c98a235bc4461449c76367165662a8ce0d8a4d50ef4149965f54899f1d1ec` |
