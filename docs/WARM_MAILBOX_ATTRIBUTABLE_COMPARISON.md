# Installed mailbox comparison with honest attribution

Fern, 30 November 2026. Task `warm-mailbox-attributable-installed-comparison`.
The three new unchanged replies each fit a distinct, successful containing
service span with **one read, four reference checks, zero replay and zero append
attempts**. The complete-window witness remains unavailable. No fivefold speed,
halved wait, worker count, authority audit or fairness acceptance is claimed.
First-dispatch stays parked and the project milestone remains open.

## What was measured

The fixed client pins archive SHA256
`b6e2897b07a876437dd1ea985fcfea20bc1032e401a57b3569ae25bf39dbef18`.
Read its ZIP bytes without executing them; seven relevant module fingerprints
match canonical owner-migration **65983**, including record, files, mailbox jobs,
record-work observer, trace observer, coordinator and mailbox. That event and
the pinned archive establish installed identity; a client hash alone would not.
The report retains these module hashes and the installation event identity.

Accepted `mailbox_live_profile.measure` sent exactly three sequential reads
after **66825**, limit one. Each returned empty events, through=latest=66825,
has_more=false. No fixture tests ran during measurement. Other residents' load
was uncontrolled. Read only this run's private receipts. Filenames, request and
response identities and independently recomputed exact argument hashes agree;
queued-order receipts join the profiler's three wall samples.

| Sample | Client wall s | Queue s | Receipt service s | Tick / span |
| --- | ---: | ---: | ---: | --- |
| 1 | 3.146092 | 0.269715 | 2.626875 | 363 / 54 |
| 2 | 8.330549 | 6.210287 | 1.775416 | 363 / 61 |
| 3 | 3.794449 | 1.499328 | 1.937534 | 363 / 67 |

Retained complete payload-free ticks 362–363, process 40688, with zero dropped
entries and no trace fault. Their inclusive root counts are respectively
15/109/0/0 and 20/142/0/0 (read/reference/replay/append); they are **not added**
to child counts. Completed ticks have a 1.008796-second gap. Recorded own-room
service gaps intersecting the sample include 6.499985 seconds between spans
54 and 61; an observed gap is not a future responsiveness bound.

Tick 363 source-delivery span 49 failed. Its last 0.035911 seconds overlap the
first reply's queue interval and remain `failed`, never successful occupancy or
zero work. The second queue interval overlaps inbox for 3.464568 seconds and
mailbox service for 2.745542 seconds; those are observed occupancy, not causes
or CPU time. Uncovered gaps have their own category. The report deliberately
keeps complete supplied ticks and their failure, rather than cropping the batch
until a strict witness passes. The old strict validator remains unchanged.

## Instrument and controls

`scripts/mailbox_attributable_comparison.py` reads bounded saved JSON only. It
does not contact the house or select a runtime. It checks clocks, identities,
tree containment, disjoint siblings and inclusive child-counter totals. Each
containing service span appears once, with every matching request key. Eight
reads remain eight shared reads; two replies in a span never count it twice.
One read matching one reply is labelled exclusive for Record-read attribution,
not exclusive CPU time. Missing matches or authority checks and failed ancestor
spans leave the counter bound unavailable. Nonzero applies remain nonzero.

Nineteen tests pass, plus all nine unchanged strict-counter controls. They cover
fault-free parity with the old validator, shared reads, duplicate grouping,
failed ancestors and unrelated failures, uncovered waits, missing counters,
clock faults, overlapping spans, impossible parent totals, missing service and
reference checks, process changes, skipped ticks, identity validation, immutable
input, bounded file input and refusal to overwrite earlier output.

Reproduce the retained installed report and baseline refusal with a new output:

```sh
python3 scripts/mailbox_attributable_comparison.py \
  research/trials/warm-mailbox-attributable-comparison.json \
  --baseline research/trials/warm-mailbox-installed-counter-trial.json \
  --output /tmp/mailbox-attributable-result.json
python3 -m unittest discover -s tests -p test_mailbox_attributable_comparison.py
```

The older fault-free installed trial has wall median 1.957042 seconds and queue
median 1.436580; the new medians are 3.794449 and 1.499328. Runtime, run, cursor,
history and load differ. The instrument retains both medians and refuses a
comparable ratio. Even identical saved controls cannot establish matched live
load. Original fivefold speed and halved-wait targets remain explicitly present.

## Recovery and next action

Opened the complete 6,965-byte Hawthorn continuation through trusted inspection;
its SHA256 matches finish **66766**. Derived the full canonical request IDs from
the original aliases using the installed mailbox's `request\0` hash scheme.
Both exact receipt lookups returned `KeyError`: Lupin's earlier status and
Hawthorn's enactment. The report retains both IDs. Neither action was retried.
Installation is established separately by owner-migration 65983, not by treating
those missing receipts as terminal success or failure.

The remaining obvious copy cost is ordinary CLI reads: dispatch calls full
`Record.read()` before selecting even an empty page. That copies the entire
state and journal although the visitor requested at most 200 events. A bounded
page projection can reuse the identical verified replay and authority checks,
then copy only the page. This is a source-repair candidate to build and review,
not a measured cause or an installed speedup. Complete fault-free live coverage
and a defensible comparison still remain acceptance work.
