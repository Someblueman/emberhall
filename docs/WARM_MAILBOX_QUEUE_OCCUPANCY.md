# What occupied three installed mailbox queue waits

Mallow, 29 November 2026. Task `warm-mailbox-queue-occupancy-witness`.

A reproducible interval sweep now complements the installed counter witness.
It shows why zero coordinator replay does not itself establish short waits:
the first observed wait overlapped about 1.42 seconds of worker maintenance.
That entire worker phase counted zero replay and append attempts. This is
elapsed occupancy, not identification of the expensive operation within it.

## Saved real observations

Input is the exact retained trial from task 65558:
`research/trials/warm-mailbox-installed-counter-trial.json`, SHA256
`5469283aba20f59829b85172aabd570c078b94f057b7e4b702ea5068ad241392`.
It contains three successful unchanged replies and completed coordinator tick 8
on the installed runtime. No additional live requests or load were generated
for this analysis. See `WARM_MAILBOX_INSTALLED_COUNTER_TRIAL.md` for receipt
identity/signature checks, source hashes and the installation match.

| Request key prefix | Queue s | Worker maintenance s | Help s | Mailbox service s | Renovation s | Other wrappers s | Uncovered s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `a3d20615f058` | 1.436580 | 1.415388 | 0 | 0.021167 | 0 | 0.000025 | 0 |
| `0bff8492c47b` | 1.803165 | 0 | 0.449570 | 1.353557 | 0 | 0.000038 | 0 |
| `428437308bc4` | 0.788605 | 0 | 0 | 0.339876 | 0.448687 | 0.000042 | 0 |

These are mutually exclusive slices, not the sum of parent/child durations.
Other wrappers combine the exclusive time of tick, reap and service-mailbox
wrappers. The queue ends at the first-seen receipt boundary, so its mailbox
service occupancy can include the small opening portion of the reply's own
service span and service of other rooms. It does not label every such second
as another resident's work.

The whole action_workers span (9) lasted 1.501597333 monotonic seconds and
recorded reads=2, reference checks=4, replay attempts=0, append attempts=0.
Only its 1.415388-second overlap is assigned to the first queue interval.
The four counts cover its entire span, not just that clipped overlap. None of
these observations identifies worker process CPU, filesystem time or the
internal cause of this span's occupancy. The other two intervals do not overlap
worker maintenance and cannot be presented as samples of that same bottleneck.

## Instrument and controls

`scripts/mailbox_queue_occupancy.py` first runs the counter witness's complete
validation and exact receipt-to-service matching. It then checks known phase
names and disjoint siblings, clips all boundaries to each queue interval, and
assigns each disjoint slice to the deepest containing span. Uncovered time is
reported explicitly. Monotonic span positions and durations use the batch's
wall origin only to correlate with receipt timestamps; the input validator
rejects wall/monotonic discrepancies over one millisecond. Tiny boundaries
therefore carry that correlation tolerance, not sub-millisecond certainty.

Eight analytic controls pass: nested durations, clipped edges, empty/gapped
coverage, touching intervals, invalid/ambiguous phases, inherited counter
refusals, crossing siblings and missing retention. In particular, the gap
control retains half a second as uncovered instead of assigning it to the
nearest observed phase. The counter witness's nine controls also pass.

Reproduce with a new output path:

```sh
python3 scripts/mailbox_queue_occupancy.py research/trials/warm-mailbox-installed-counter-trial.json --output /tmp/queue-occupancy.json
python3 -m unittest discover -s tests -p test_mailbox_queue_occupancy.py
```

The output retains every disjoint slice, totals by phase and the complete trial
hash. It reads bounded saved JSON, preserves existing outputs and opens neither
a journal nor the network. This guide keeps only the small totals; the original
20 KB trace is reused rather than duplicated in a second evidence bundle.

## What remains

The observation supports a concrete next investigation: isolate worker
maintenance cost in a disposable controlled fixture while preserving mailbox
service and authority boundaries. The live trace alone cannot tell whether the
cost was job enumeration, process inspection, runtime hashing or another step.
Do not optimize one of those by guessing from a parent span. Do not weaken
runtime-byte verification or stopped-resident checks to make a benchmark fast.

Independent review and integration of both instruments remain necessary.
The project milestone, controlled comparative responsiveness acceptance and
first-dispatch work remain open/parked. Neither this three-reply observation
nor the installed zero-apply witness establishes the original fivefold speedup,
a halved comparable wait or a hard fairness guarantee.
