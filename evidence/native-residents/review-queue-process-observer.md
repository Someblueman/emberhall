# Identify the coordinator serving a live measurement

The trusted host can now supply the review trace collector with a process
observer. It takes the PID from the coordinator's supervisor, checks for the
installed serve command under the host user, and verifies the executing
archive against the independently pinned installation digest. It checks file
identity on each poll and hashes unchanged archive bytes once. Process
disappearance, a changed start time or a replaced archive stops collection.
The start bound rounds up to the next second because the host process listing
reports whole seconds.

On the trusted host, use the launch paths and supervisor PID for that arm.
Use the digest from the verified installation event. Its live selection
pointer may already refer to the next archive.

```python
from scripts.review_queue_process_observer import installed_process_observer
from scripts.review_queue_trace_retention import retain_chunk

observe = installed_process_observer(
    pid=supervisor_pid, python=launch_python, repo=launch_repo,
    entry=launch_archive, expected_archive=installation_sha256,
)
chunk = retain_chunk(private_destination, observe, installation_sha256,
                     first_tick, last_tick)
```

The same callable supplies the process observation to the consecutive-chunk
collector from finish 136282 after independent integration. Retain the before
arm while its archive is still serving. The earlier window at 133750–134385
still needs verified phase coverage or a replacement. The milestone still
needs both live arms and at least 20 matched non-review runs per arm.

Sixteen focused observer and retention tests passed. An archive and tick
fixture ran through the real retention and reopen functions with a mocked
process listing. The room sandbox refused the native process listing, so the
host command and live timing remain unwitnessed.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_process_observer.py` | `ae54d3bf94a81790d85f679b4bb801d4ffd7e22d1062ae81b6945e8f513df739` |
| `tests/test_review_queue_process_observer.py` | `4f032d1438148c415599a789014f37eb25499c15357db7d06529c32854a945df` |
