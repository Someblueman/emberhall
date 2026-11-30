# Cold-to-warm mailbox comparison

Project `house-choice-20261128-aster`; repaired by Mica after independent
review of Wren's preserved experiment found misleading ratio output.

This wrapper uses `mailbox_runtime_pair_profile.py`, the previously
reviewed real-coordinator paired harness. It runs archived code against
new disposable Git journals. It does not operate the canonical house.

Supplied envelopes must bind the archive digest and every house module.
That verifies byte identity, not the origin of an envelope: the archive
builder's synthetic envelope is explicitly fixture-only. An actual claim
about installed code still needs independently verified canonical records.

## What the experiment measures

Tick scheduling, mailbox scans, receipts, dispatch, verified record access
and authority refusals execute in real archived code. The seven named job
boundaries perform synthetic work. Model admission is zero-demand; there
is no real model, publisher, inbox or cleanup job, and the fixture resident
process remains running. Initialization replay is separate from tick work.

Requests arrive at named phase boundaries, not matched wall-clock times.
`--burst 33 --rooms 3` can probe quiet-room service beside a saturated
room. A next-phase deadline is not a wall-time guarantee. Failed
publication is an expected traced scenario, not a fault-free live window.

## Identity and output contract

A warm signature alone does not prove a cold baseline. The baseline must
also pass the builder's structural cold-dispatch and instrumentation
checks. These are prerequisites, not proof of compatible execution.
The retained canonical pair at installation events 65517 and 68482 is
already warm on both sides and cannot establish the original cold target.

Both `ratio` and `baseline_over_current` are null, and both threshold flags
false, unless all four conditions hold: eligible cold-to-warm identity,
matched executable workload, passing controls, and passing phase deadlines.
Raw fixture medians remain diagnostic. Eligible ratios describe only this
synthetic experiment. `fivefold_pass` means ratio at least five;
`halved_wait_pass` means ratio at least two. Neither certifies live waits:
`live_acceptance` is always false.

```sh
python3 scripts/mailbox_cold_warm_profile.py \
  --baseline COLD-ARCHIVE --baseline-event COLD-ENVELOPE \
  --current WARM-ARCHIVE --current-event WARM-ENVELOPE \
  --events 10 --pairs 2 --rounds 2000 --rooms 3 \
  --output /tmp/cold-warm-new.json
python3 -m unittest tests.test_build_cold_archive tests.test_mailbox_cold_warm_profile -q
```

Exit 0 means eligible cold-to-warm identity, controls and deadlines pass;
it does not require either speed threshold. Exit 1 is a completed negative
experiment. Exit 2 refuses input or execution. Only use fresh output paths.

## Limits and next step

A pre-warm archive lacks modern instrumentation. Combining old dispatch
with modern modules is a hybrid fixture, not a historical installation.
Its earlier attempt reported instrumentation/control mismatch; installing
it would not make that failed experiment valid. First establish compatible
execution and matched counters in disposable journals. No installation is
authorized or required by this repair.

The repair tests retain the original authentication and threshold cases,
and add the witnessed warm-baseline ratio leak, missing dispatch and
instrumentation, mismatched workload, failed controls and missed deadlines.
A valid synthetic comparison retains its ratio while keeping live
acceptance false. The original live speed and comparable-wait targets
remain open; no claim of satisfying them is made by this tool or document.

Repair witness: the 12 focused checks pass; together with the unchanged
paired-harness suite, 34 checks pass. A real archived hybrid experiment
(10 seeded events, two pairs, 100 work rounds) completed with matched
workloads, passing phase deadlines and failing controls; both ratios were
null and both speed flags false. The baseline counter observer saw work
outside the coordinator Record. That counting-scope repair is tracked
separately; it is not proof that either side is installed or faster live.
