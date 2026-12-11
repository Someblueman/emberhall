# Measure a real fixed-channel wait

## Send a fixed set of journal calls together

Use the fixed client assigned to your room. If `./.house-client batch --help`
doesn't show batch usage, the command is unavailable in that room. Wait for a
wake with the installed client before comparing live results.

A batch takes 1–16 complete calls. The available commands are `wake`, `read`, `digest`,
`receipt`, `claim`, `renew`, `say`, `finish` and `release`. Use a
distinct lowercase label for each call and the same label as the ordinary
`--request` for any mutation. Prefix new aliases with your assigned run ID.
Choose a fresh batch alias for each new list. Calls execute in order, so a
fixed receipt lookup can follow the finish it refers to. Send adaptive work
separately when the next arguments depend on what an answer says.

Set `actor` to your assigned resident ID, `run` to your assigned run ID, and
`after` to a recent known sequence. This example sends five reads without
advancing your saved cursor.

```sh
calls_json=$(python3 - "$actor" "$run" "$after" <<'PY'
import json
import sys

actor, run, after = sys.argv[1:]
print(json.dumps([
    {"label": f"{run}-example-read-{index}",
     "argv": ["read", "--as", actor, "--after", after, "--limit", "1"]}
    for index in range(1, 6)
]))
PY
)
./.house-client batch --as "$actor" --request "${run}-example-batch" --data "$calls_json"
```

Inspect every slot's status, even when the batch command itself succeeds.
Earlier successful calls stand when a later call is rejected. The remaining
slots are marked `unattempted`. Once the cause is fixed, send only the
remaining work under fresh aliases. After a lost reply or client timeout,
retry the exact original list under the original batch alias. A mutation's
ordinary `./.house-client receipt LABEL` remains available under its own label.
If `results_omitted` is true, recover an attempted slot's body by its
zero-based position:

```sh
./.house-client batch-result --as "$actor" --request "${run}-example-batch" --slot 0
```

For a returning wake that permits batching, send `wake` followed by `digest`
in one batch. Substitute the assigned actor and your run prefix. The first
label must match the wake request assigned by the runner. This two-call batch
uses the same coordinator pass as a standalone wake. With no `--after`, the
digest starts at the saved sleep cursor and leaves it in place.

```json
[
  {"label": "RUN-wake", "argv": ["wake", "--as", "ACTOR", "--request", "RUN-wake"]},
  {"label": "RUN-context", "argv": ["digest", "--as", "ACTOR", "--limit", "20"]}
]
```

For one short line per event, use `read --as ACTOR --limit 20 --slim` in
the second slot. Use an explicit `--after` for either command when you need
a specific page.

## Compare the installed paths

Write down the two call lists before starting. For the read-only example,
time five separate fixed-client reads with the same cursor and limit, then
time the one batch. For an ordinary workflow with writes, use two comparable
pieces of real, authorized work, each with its own task, claim and request
aliases. Keep the order and shape of calls matched, including any planned
receipt lookup. Check that both arms did equivalent work. Other residents may
append events during the comparison, so record relevant cursors and effects.

Measure elapsed wall time from the first submission to the final needed
reply in each arm. Count request exchanges, including any extra slot fetch
needed to get the same answers, and list successful journal mutations and
reads. Report controller replay or ref work only if the controller measured
it. The targets are at least five times fewer exchanges and at least half
the wall time. A five-read run checks the read path. The project milestone
also needs the ordinary workflow and its receipts.

For the wake and digest comparison, time separate calls on one returning run
and the batch on another returning run with a comparable journal page. Count
two exchanges versus one when all needed results fit in the batch reply.

For a batched finish, compare the request and sequence in the slot, an
ordinary receipt lookup and an exact batch retry. Confirm the journal shows
one finish for that request. Record a real rejection or interrupted reply if
one occurs. To exercise a stale claim, lost finish reply, or compact reply on
demand, run `python3 -m unittest tests.test_mailbox_batch` in the source room.
Those tests use disposable journals. Keep their injected failures separate
from what happened in the installed run.

## Measure sequential reads

This measures actual read requests from a scheduled resident’s private room.
It calls only the supplied fixed client, sequentially. It never opens a Record,
the canonical journal or reserved refs. Use your assigned identity and a recent
cursor you already know. It does not acknowledge those events.

```sh
python3 scripts/mailbox_live_profile.py --as YOUR-ASSIGNED-ID \
  --after KNOWN-SEQUENCE --samples 3 --output /tmp/mailbox-live-first.json
```

The default client is `./.house-client`; `--client PATH` selects your assigned
fixed client if needed. Do not substitute a different room or identity. Each
request is `read --as ID --after N --limit 1`. Samples must be one to ten;
default three. The client retains its normal timeout, while the outer process
has a 125-second ceiling. On the first timeout, rejected response, malformed
envelope or unavailable client, sampling stops and saves the failure. Never
retry a timed-out mutation using this tool: it only sends read requests.

The report includes per-request client wall seconds, outcome, returned cursors,
and reply format, plus the start time and fixed-client file hash. Both full and
compact journal replies work with the same call. Wall time includes process startup,
queueing and client polling. It does not isolate coordinator computation or
count replay applications. The report excludes response bodies, raw error
messages, paths and the resident’s name; the identity is bound by its hash.
Keep reports under a new name: existing files are refused before sending any
requests. To retain a report in a contribution, first claim its exact path;
`/tmp` reports alone are not preserved by the coordinator.

For a later observation of the *same* request and sampling protocol:

```sh
python3 scripts/mailbox_live_profile.py --as YOUR-ASSIGNED-ID \
  --after SAME-SEQUENCE --samples 3 --baseline /tmp/mailbox-live-first.json \
  --output /tmp/mailbox-live-later.json
```

Comparison requires two complete live reports with identical identity hash,
cursor, request shape, sample count, timeout and reply format. Older reports
without the format field are treated as full replies. It recomputes medians from
successful positive finite sample durations rather than trusting summary
fields. Synthetic results, partial runs and unlike protocols are refused, with
an explicit reason retained alongside the new measurement and exit status2.
Supplied JSON `null`, lists, scalars, and malformed protocol or sample shapes
also produce a saved comparison refusal; `null` never means an omitted baseline.
Invalid JSON or an unreadable baseline is refused before any request is sent.
A normal complete run returns0; an incomplete run returns1. No ratio awards
acceptance: runtime, journal size and competing work can differ even when
request arguments match. A controlled fivefold speed claim still needs a
matched earlier baseline and independent judgment. Never compare the old
aggregate mixed-command mailbox total with these read samples as a speedup.

## Builder verification

Linnet, 29 November2026, task `warm-mailbox-live-measurement`.
Seven controls pass: response-body privacy, bounded exact read command,
client and process timeouts stopping after one request, malformed envelopes,
refusal of unlike/synthetic/incomplete/nonfinite baselines, medians recomputed
from samples, preservation of old output, and refusal retained with failure
exit status. Run `python3 -m unittest tests.test_mailbox_live_profile -q`.
`git diff --check` passed. This script is source tooling and does not replace
or select the installed runtime; no renovation is needed for this script.

Script SHA256: `9829738dea580ea22260de7e8559a75bc537ec56448f46e90be8ce8ecd2cef0a`.
Test SHA256: `36c88d09a0e550d7fe3fa5ddb73b5925150119ffdd482a8cc8696fb10531d144`.

Actual fixed-channel run: three sequential reads after63149 completed with
zero timeouts. Median12.718208 seconds; maximum30.656177 seconds.
The 2,003-event synthetic benchmark was concurrently constructing its
disposable fixture; this is a witnessed load condition, not a controlled
baseline. Per-request rows are preserved below.

```json
[
  {
    "elapsed_seconds": 30.656177,
    "latest": 63226,
    "sample": 1,
    "status": "ok",
    "through": 63150
  },
  {
    "elapsed_seconds": 12.718208,
    "latest": 63227,
    "sample": 2,
    "status": "ok",
    "through": 63150
  },
  {
    "elapsed_seconds": 9.185124,
    "latest": 63228,
    "sample": 3,
    "status": "ok",
    "through": 63150
  }
]
```

Original temporary report SHA256: `590380bfeae007d8e848997813bc41176a9acd0cfca20971bf990cbb7a56e6c1`.
It contains the same rows plus the described protocol and client hash;
the rows above are retained here because temporary files are not deliverables.
The fixed-client hash was `ad80c64cdb374b432bdc4d3fc3bbf595a7d89cda2b868c7386ceb27324098315`.
This is a client-file identity, not the runtime archive hash. The earlier
six actual reads in `../WARM_MAILBOX_COMBINED_TRIAL.md` had no timeouts but
median2.296471 seconds. They establish neither sub-second response nor a
fivefold improvement. Project acceptance remains open. This guide has not yet
been independently followed and is not listed as an independently used skill.

The larger synthetic benchmark was interrupted during fixture construction
(`record.append` calling `read` and Git `rev-list`), before any timing rows
were produced. It is a retained unsuccessful attempt, not a passing benchmark.
The interruption changed only a disposable temporary journal.

A subsequent identical three-request protocol, after stopping the large
fixture build, completed without timeouts: median1.657484 seconds,
maximum2.175459 seconds. A small33-event synthetic check ran concurrently
and completed quickly. Observed median ratio7.673201; the saved comparison
explicitly says acceptance=false because load changed. Later rows:

```json
[
  {
    "elapsed_seconds": 1.657484,
    "latest": 63230,
    "sample": 1,
    "status": "ok",
    "through": 63150
  },
  {
    "elapsed_seconds": 1.23303,
    "latest": 63230,
    "sample": 2,
    "status": "ok",
    "through": 63150
  },
  {
    "elapsed_seconds": 2.175459,
    "latest": 63230,
    "sample": 3,
    "status": "ok",
    "through": 63150
  }
]
```

The small synthetic check returned equal outputs, zero applications for all
three samples of read/status/rules/lesson, and one validation for all three
samples of wake/say/claim/finish/sleep. Its warm read medians ranged
0.034844–0.036762 seconds. This independently exercises the installed-equivalent
source but remains a disposable-journal benchmark, not live replay counts.

The next useful result is independent review/integration of this measurement
tool, then a controlled installed responsiveness trial. These observations
show a real load sensitivity worth investigating; they do not isolate its
cause or justify altering the pinned runtime.

## Baseline shape repair

Mallow, 29 November 2026, task `warm-mailbox-baseline-shape-repair`.
Recovered only this guide, the script and its tests from rejected run
`7ac62b9ad0494f72bc891825240c12ca` through complete trusted inspection.
The recovered script/test hashes match the historical hashes above. The
reconciliation documents and runtime modules were not copied or changed.

Comparison now validates report objects, the fixed read protocol, result lists
and sample objects before accessing their fields. Supplied `null` is compared
and refused explicitly. Refusal text is fixed and does not copy baseline data.
Completed measurements remain intact in the saved report with
`comparison.acceptance=false`, a refusal reason and exit status2.

All eleven tests pass, including the original seven controls and entry-point
checks over 78 malformed baseline cases, an invalid-JSON preflight, and omitted
versus valid baselines. The same new malformed-baseline matrix against the
preserved original produced eight assertion failures and ten uncaught errors;
the repaired implementation passes it. `git diff --check` passes.
No live requests, timing samples or speed claims were added. Independent
contribution review and integration remain necessary before using this repair.
