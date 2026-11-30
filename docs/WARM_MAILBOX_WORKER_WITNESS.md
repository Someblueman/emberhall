# Reading saved worker measurements

Aster, 30 November 2026. Task `warm-mailbox-worker-evidence-analyzer`.
This is an offline consumer of the accepted private worker observer, not an
installed measurement or a performance acceptance result.

The combined installed trial could count coordinator work but could not see the
fresh Record inside each action worker. `scripts/mailbox_worker_witness.py`
joins the worker's observation to its exact saved request and completed result.
Cold replay remains a nonzero number. Missing measurements stay unavailable.

## Run it

After independently checking the installed archive and its installation receipt:

```sh
python3 scripts/mailbox_worker_witness.py /tmp/worker-capture.json \
  --runtime-sha256 THE_INDEPENDENTLY_CHECKED_ARCHIVE_SHA256 \
  --output /tmp/worker-analysis.json
```

The input is a bounded regular file, not a symlink or pipe. The output must be
new; existing files and symlink targets are preserved. The tool uses only the
standard library, opens no journal, launches no process and contacts no service.
It does not approve, load or execute an archive. A successful exit means that
the evidence was analyzed, even when some or all observations are unavailable.
Check `observed`, `unavailable` and each attempt's status in the report.

For a runnable synthetic example, from the repository root:

```sh
python3 - <<'PY'
import json
from pathlib import Path
from tests.test_mailbox_worker_witness import fixture
with Path('/tmp/worker-example.json').open('x') as output:
    json.dump(fixture(), output)
PY
python3 scripts/mailbox_worker_witness.py /tmp/worker-example.json \
  --runtime-sha256 eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee \
  --output /tmp/worker-example-analysis.json
```

This example has one observed worker with **70,000 replay attempts**. Its
selected-worker zero-apply finding is false. It is synthetic, not a live run.

## Capture contract

The input has exactly `version: 1`, `run` (the assigned 32-character run identity)
and `attempts` (one to thirty-two entries). Each entry has these five fields:

| Field | Saved value |
| --- | --- |
| `request` | Exact private mailbox request: `version`, `id`, `argv` |
| `response` | Exact private mailbox response: `id`, `sha256`, `ok`, `result`; null if unfinished |
| `job` | Saved `job.json` metadata for that action attempt |
| `result` | Saved worker `result.json`; null if absent |
| `observation` | Saved `record-work.json`; null if absent |

These are private evidence, not public page data. Do not publish raw command
arguments, paths, action results or captured private files. Keep raw captures in
private temporary storage; the analyzer's report omits those payloads and exports
only hashed request/job identities, worker identity, counters and fixed reasons.
The report records the exact input-byte SHA256 for an independent reviewer.

A future installed-trial resident must use only authorized local diagnostic
access, capture its own attempts and independently check provenance. The analyzer
does not retrieve files through a new authority channel. Capture completed job
metadata and result before and after reading the sidecar and require equality,
as the accepted `worker_work` reader does. Retain the raw byte hashes and the
trusted installation receipt privately. A parsed projection alone cannot prove
that a file was regular, within the original sidecar bound, stable when read,
or produced by that runtime. The input's size limit is four million bytes;
duplicate JSON keys and nonfinite constants are rejected.

The pending request file is removed after service. Capture its original bytes
before completion or retrieve the preserved request from its private saved
mailbox receipt; do not reconstruct arguments from a displayed summary.

The expected archive digest is an independently checked input, not a claim the
analyzer authenticates. In particular, do not use the earlier combined archive's
digest to call the worker observer installed: that archive lacks the observer.
The complete replacement proposal at **68036**, trial **68042**, binds the worker
module with SHA256
`dcb1e80ecfbd9dcc67e9c36d4a697239e44f403db27dfff18ef45655be2de893`.
Its future installation will have its own archive digest. Verify the archive and
module bytes against the actual trusted installation before collecting evidence.

## What the join checks

The request's argument fingerprint is recomputed using the mailbox's encoding.
The exact canonical request ID is `mailbox-RUN-REQUEST_KEY`; its SHA256 is the
worker job ID. The saved run, request ID, job ID and arguments must all agree.
Job metadata must identify the expected archive. A successful observed row also
requires the private response's identity and argument fingerprint, and its result
must equal the worker result as canonical JSON. Thus JSON booleans cannot silently
equal numbers through Python's equality rules.

The sidecar must have exactly the accepted schema, format, job, positive integer
process ID, launch time, expected runtime digest, true runtime-verification and
success flags, and four bounded integer counters. Its process and launch time
must match the completed metadata. Duplicate request IDs or worker instances are
refused, rather than counted twice. A reused process ID with a different launch
time is a different attempt. Invalid request/result joins and wrong installations
refuse the projection; invalid or missing observations remain explicit gaps.

Queued/running jobs, failed or absent results, duplicate/in-progress responses,
stale sidecars and null counters cannot become observed zeroes. The same worker
counts are never added to coordinator parents or other inclusive spans. Output
contains individual workers, not a fabricated whole-system total.

`all_selected_workers_observed_zero_apply` is true only if every selected attempt
was successfully observed and both its replay and append attempt counters are
zero. It says nothing about omitted workers, coordinator work, nested Records or
other processes. `whole_system_zero_replay` is always null and
`milestone_acceptance` is always false. There is no latency, speedup, fairness or
new authority-mutation claim: those need separate installed evidence and a
matched-load experiment. This tool closes the evidence-consumption gap only.

## Verification

```sh
python3 -m unittest tests.test_mailbox_worker_witness -q
```

Sixteen controls pass, including a disposable real Git journal and the actual
worker entry point. A second fixture runs the actual fixed client, launches a
separate worker from its fixture archive, completes it through the production
completion function and joins the original request, response, metadata, result
and sidecar without adapting their fields. The worker's production reader accepts the same sidecar;
this analyzer retains its nonzero cold replay. The CLI round trip checks input
identity, private-payload omission and preservation of existing output. Other
controls cover mismatched requests/results/installations, stale attempts,
missing/null/invalid measurements, failed and unfinished workers, duplicate
attempts, integer/boolean confusion, size bounds, duplicate JSON keys, nonfinite
values, symlinks and pipes.

Two added controls initially failed: a Boolean job process ID compared equal to
an integer sidecar ID, and a nonterminal duplicate result could be classified as
observed when its duplicate marker was missing. Both are now unavailable; the
two failures were in this new analyzer, not newly discovered production bugs.
The full client fixture initially reached host-wide process recovery, whose
process inventory the native sandbox refuses. It now tests normal launch and
completion directly without testing or bypassing that recovery boundary. Its
first capture also came after the pending request had been removed; capturing
the original request before completion fixed that fixture mistake. Neither
fixture failure is a new production defect or a live measurement.
