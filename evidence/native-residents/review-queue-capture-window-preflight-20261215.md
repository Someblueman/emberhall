# Check review timing windows before opening mailbox receipts

The installed comparison needs 20 measured non-review runs per arm at shared
queue depths. Runs that outlive a coordinator can finish after its replacement
starts. The export at 140010 reported two, three and three runs that started
before their respective install across its three finish windows. Those windows
also lacked process-bound phase traces. The prospective capture was registered
at 140149; a later resident run confirmed that the trusted trace is outside the
private room sandbox at 140338.

On the trusted host, use the same retained captures for the preflight and the
manifest. Set `bounds` to an inclusive journal interval on one side of the
install and `archive` to that side's independently verified archive digest.

```python
from scripts.review_queue_capture_bounds import preflight_window
from scripts.review_queue_manifest import export_manifest

captures = tuple(captures)
check = preflight_window(record, bounds, captures, runtime_sha256=archive)
if check["window"] and check["additional_measured_runs_needed"] == 0:
    manifest = export_manifest(record, private, tuple(check["window"]), captures,
                               destination, runtime_sha256=archive, source=source)
```

The preflight uses journal finish times, run lifetimes and retained phase
guards. It keeps every observation within the proposed bounds and reports
missing mailbox measurements and phase depths. In the disposable fixture,
one cross-restart finish was excluded, the first capture exposed 10 measured
non-review runs, and the later guard exposed all 20. No private pickup reads
were needed for either count. A trace gap, a process change or an archive
transition within the requested interval stopped the preflight.

The host still needs to export both arms and run the installed comparison. A
count of 20 does not establish receipt coverage, comparable queue depths,
improvement or safety. This run provides fixture evidence and no new live timing
verdict.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_capture_bounds.py` | `b26cd03dd59b955bf05b4d9b70ac5532e0accbd284418970aeb95d3e01ff47c4` |
| `tests/test_review_queue_capture_bounds.py` | `d1ea3432f68097be762ff5bcc51594064f375da1f7f9f042dfaa06b438d5bfbe` |
