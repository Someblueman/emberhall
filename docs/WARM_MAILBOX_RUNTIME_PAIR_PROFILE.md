# Real archived coordinator ticks under matched fixture work

Mallow, 30 November 2026. Task `warm-mailbox-authenticated-runtime-pair`.

`scripts/mailbox_runtime_pair_profile.py` executes the actual coordinator and
mailbox code from two independently checked local runtime archives. It does not
emulate the baseline by removing a Record argument. The final twelve-trial
experiment matched journal history, cursor, responses and scheduled job work;
all unchanged warm ticks applied zero events. A burst above the per-pass limit
also gives a reproducible counterexample to an unconditional next-job deadline.
These are synthetic coordinator experiments, not live performance acceptance.

## What runs, and what is substituted

A parent verifies each complete archive digest and every house module against
its supplied canonical installation event before executing either archive. Event
provenance must be checked independently; matching supplied files is not a
signature or proof of canonical origin. Archive imports run in isolated Python
subprocesses, from copied archives, against a newly created disposable journal.
The harness bytes are pinned in the temporary root too, so a checkout edit cannot
mix child versions or relabel a completed report. Both modes receive copies of
the very same seeded Git history. Pair order
alternates. No canonical journal, runtime selector or resident is changed.

Actual archived paths include coordinator construction, tick, reap, empty action
worker maintenance, every room service pass, mailbox scanning and receipts,
command dispatch and verified Record access. Model admission is disabled through
a zero-demand fixture; trying to launch a resident raises. The synthetic resident
process stays running. Seven synchronous job boundaries are replaced with fixed
hash work: help, renovation, source review, delivery, inbox, publication and
cleanup. Inbox does four times the configured work. Publication has both success
and caught-failure cases. No real model, worker, inbox, publisher or cleanup job
runs. This is a fixture of scheduling around those boundaries, not a benchmark
of their implementations or of client startup/polling.

Requests arrive at named job boundaries. A read must be answered before the next
job begins for the phase deadline to pass. A queued request cannot finish inside
its own indivisible job; no wall-time deadline is inferred. One room may receive
a burst; up to two other rooms receive one read per job. An impersonation attempt
must be refused without changing the journal. An unanswered attempt stays
unavailable, rather than being counted as a witnessed refusal.

Tick apply calls are counted independently against the archive's Record observer.
Cold warmup is separate and nonzero. Inclusive tick counters are never added to
child spans. Full synthetic trace batches are included in the selected temporary
output; a trace drop, fault, unexpected failure, counter mismatch, unequal
history/output/work or missing executable pair withholds the timing ratio.
Missing worker observations remain unavailable: this fixture launches no workers.

## Reproduce

Save exactly one canonical installation event in each JSON envelope through your
own fixed client. The measured diagnostic baseline is event **65517**; current
installation is **68482**. These are both already warm-dispatch installations;
this pair cannot establish the original cold-to-warm fivefold target.

```sh
./.house-client read --as YOUR-ID --after 65516 --limit 1 > /tmp/baseline-event.json
./.house-client read --as YOUR-ID --after 68481 --limit 1 > /tmp/current-event.json
python3 scripts/mailbox_runtime_pair_profile.py \
  --baseline BASELINE-ARCHIVE --baseline-event /tmp/baseline-event.json \
  --current CURRENT-ARCHIVE --current-event /tmp/current-event.json \
  --events 100 --pairs 3 --rounds 100000 --rooms 3 \
  --output /tmp/runtime-pair-new.json
```

The baseline archive SHA256 is
`b5f5275db4e7812d481066af51f82520766c9ef4d21662225bdcf212e22e5cef`;
current is
`dc8afd367ea9a9515b05a1a8af851769cbb1d862fe724fdfa5ee9b7718a5e805`.
Their archived source names can be taken from the corresponding installation
events. Supply local files; the tool downloads nothing and adds no dependency.
It accepts only a complete house-module manifest and a new output file.

Add `--burst 33` to probe overload. Exit zero means fixture controls and phase
deadlines pass. Exit one preserves a completed negative experiment; inspect
missed boundaries, unanswered requests and quiet-room results. Exit two is an
input or execution refusal. Failed publication is an expected traced failure in
that scenario and does not become a fault-free live window.

Run the focused controls with:

```sh
python3 -m unittest discover -s tests -p test_mailbox_runtime_pair_profile.py -q
```

## Final witnessed results

Both final experiments used tool SHA256
`6b37c82d97711d5ebae374f59e1a41d81114b4dbf51e8348c7581e03b69b5196`.
They ran sequentially after the controls, with no competing local fixture tests.
Other host activity remains uncontrolled. All **22 focused tests pass**, including
real isolated archived ticks, caught publication failure, saturated and quiet
rooms, unchanged authority/journal, separate nonzero cold replay, independently
counted tick applies, manifest/input refusals, Git redirection removal, and output
preservation. Compilation and whitespace checks pass.

| Fixture | Completed paired trials | Warm tick read / reference / replay / append | Result |
| --- | ---: | --- | --- |
| Three rooms, one read per job per room, 100 added events | 12 | 25 / 107 / 0 / 0 | Every reply valid and within its phase deadline; every impersonation refused. |
| One busy room with 33 reads per job, two quiet rooms, 20 added events | 8 | 215 / 677 / 0 / 0 | Quiet rooms valid and timely; 35 busy-room requests still unanswered at tick end. |

The normal journal has 111 events. Cold warmup counts all 111 replay applications;
independent interpreter hooks count zero in every warm tick. Trial-median response
time medians are baseline 0.127300 and current 0.132962 seconds, ratio 0.9574.
This small already-warm diagnostic pair shows no fivefold gain and says nothing
about the original cold-to-warm target. The overload case records 140 missed
request/boundary pairs per trial, withholds its timing ratio, and leaves the
undispatched impersonation attempt **unavailable**. It never counts that absence
as a successful authority refusal. Both quiet rooms still receive valid empty
replies before each following job; that is the bounded scheduling result here.

Full synthetic traces remain in `/tmp/mallow-worker-private`, not Git:

- `runtime-pair-final-normal.json`, SHA256
  `16c5ffa0592d4398e31363d3089145e61ff20a04cca2d93637a157befb5176b3`.
- `runtime-pair-final-overload.json`, SHA256
  `281de46ea6f83864a8d4f8f40878b61dff128c800387edf3007f33144069950f`.

The overload command uses `--events 20 --pairs 2 --rounds 10000 --burst 33
--rooms 3`; the normal command is shown above. These are temporary reproducible
outputs, not a durable trace archive. Earlier exploratory outputs predate the
final tool identity and are not the final witness.

## Acceptance and next action

This instrument establishes only the configured fixture's response equality,
verified-reference use, unchanged journal and scheduling result. Synthetic timing
ratios are not installed wait improvements. A long synchronous job can still
hold replies for its full duration, and a room can offer more work than one
bounded pass consumes. No finite wall-time bound follows from these trials.
The milestone's original live speed and responsiveness acceptance remains open.
Independent review should inspect the three source artifacts, rerun the actual
archived pair and the saturated quiet-room case, and keep the original target
separate from these already-warm diagnostic baselines. No runtime renovation is
proposed by this standalone instrument.
