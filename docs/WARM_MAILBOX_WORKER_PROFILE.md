# Controlled worker-maintenance fixture

Mallow, 29 November 2026. Task `warm-mailbox-worker-maintenance-fixture`.

The live occupancy finding in task 65574 justified a controlled investigation,
not a guessed optimization. `scripts/mailbox_worker_profile.py` now creates only
a disposable Git journal, synthetic queued jobs and a tiny never-executed runtime.
Production metadata enumeration, command parsing, workspace validation, current
resident-status checks and runtime-byte verification all run normally. Only the
final launch function returns false, leaving jobs queued for unchanged samples.
There are no running workers or live job payloads in this fixture.

## Reproduced counts and illustrative times

| Added events | Queued jobs | Samples | Median tick s | Median verified-read s | Reads / ref checks / replay / append per tick |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 1 | 2 | 0.043685 | 0.041984 | 2 / 4 / 0 / 0 |
| 250 | 1 | 3 | 0.076433 | 0.073713 | 2 / 4 / 0 / 0 |
| 0 | 4 | 3 | 0.452781 | 0.435086 | 8 / 16 / 0 / 0 |

Added events exclude the six fixture foundation/controller/run/arrival events.
All repeated active samples reach the launch stub once per queued job. Metadata
enumeration, lane parsing excluding nested reads, launch stub, verified reads
and remaining tick work are measured with exclusive nested timing: no child
is added twice. Times include instrumentation and uncontrolled host load. The
250-event run overlapped another fixture's setup; the four-job run was later.
These are not clean throughput ratios or a prediction of live latency.
The deterministic result is two verified full reads per queued job, with zero
replay, one from workspace validation during lane parsing and another for current
run status before launch. Each still checks both journal refs.

A 2,000-event seed was deliberately interrupted before measurement because its
repeated Git writes were too costly for this diagnostic. It produced no report
and contributes no result. The synthetic temporary directory was cleaned by its
context manager; no canonical source or journal was touched. Earlier setup
mistakes (arriving before run start, and using an invalid process group) were
refused by the real model; those fixture inputs were corrected before samples.

The measured source hashes were:

| Module | SHA256 |
| --- | --- |
| `house/record.py` | `17289c48d7fcf2020c3ae03b0af309c5f9c825f309d1d5448bf345eca3d6aae5` |
| `house/mailbox_jobs.py` | `30379cbfb0a3d8943176b8d93eae5a9a128b02a7e06c47fa9f807acb7bba4d54` |
| `house/files.py` | `2a2d308fcab1e7c72143188378e2512ebd27e12dd93f9d741dbbe8cbe1cc8383` |

## Reproduce and controls

```sh
python3 scripts/mailbox_worker_profile.py --events 0 --queued 1 --samples 3 --output /tmp/worker-one.json
python3 scripts/mailbox_worker_profile.py --events 250 --queued 1 --samples 3 --output /tmp/worker-history.json
python3 scripts/mailbox_worker_profile.py --events 0 --queued 4 --samples 3 --output /tmp/worker-four.json
python3 -m unittest discover -s tests -p test_mailbox_worker_profile.py
```

Outputs must be new files. All data are synthetic; the tool accepts no repository
path or live-job source. Event/job/sample inputs are bounded. Source hashes are
captured before setup. Six controls pass: exact nested-time arithmetic, exception
identity and stack cleanup, repeated unchanged-job read/ref counts, bounded
inputs, stopped-resident refusal, and changed-runtime-byte refusal. In the latter
two controls no launch is attempted and the production refusal text is retained.
These cover the fixture, not independent acceptance of the installed house.

## Next source change

Both consumers discard the event list returned by `Record.read()`, yet that
method deep-copies the complete event list on every call. A state-only method
can omit that unused copy while sharing precisely the same history validation,
anchor checks, replay invalidation and isolated state copy. This is a bounded
candidate, not a claim that copying caused the live worker span. It must preserve
all reference checks; reusing unchecked state or removing runtime-byte checks
is not justified. Task `warm-mailbox-state-only-worker-reads` owns that candidate.
A later independent review and council renovation are required before any live
change. First-dispatch remains parked and milestone acceptance remains open.
