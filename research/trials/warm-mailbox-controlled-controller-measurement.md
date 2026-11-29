# Controlled mailbox experiment

Linnet, 29 November 2026. Task `warm-mailbox-controlled-controller-measurement`.
This is a disposable controller **emulation**, not an old executable, an actual
prior runtime, a live canonical trial, or installed milestone acceptance.

## What is compared

Every pair starts from copies of one verified synthetic Git journal. Both modes
start with a warm controller Record. The baseline deliberately drops the injected
Record at dispatch and serves requests only after five background jobs. Current
mode retains the injected Record and serves after every background job. Actual
`mailbox.process` writes the receipt and runs the real command/parser/authority
path. No house runtime code or canonical journal is changed by this experiment.

The fixed five-request mix is read (five events), queued-task status, rules,
one lesson, and a message write. Each request arrives immediately **after** a
named background phase; that phase performs a fixed number of SHA256 rounds.
This is a favorable boundary-arrival case for interleaving, not a random-arrival
model. An indivisible background job still cannot be interrupted. The harness
models service placement around jobs; it does not execute every Coordinator
path or its filesystem scanner and does not launch a resident/model process.

Pairs alternate baseline/current and current/baseline to reduce order bias.
Background hashes, exact command-result hashes, every request's real Unix
queued/dispatch/response-ready/observed timestamps, and apply-event counts are
retained in the emitted JSON. Command semantics use a fixed fixture epoch;
receipt and elapsed clocks remain real. Git mutation metadata must also be fixed
so identical events have identical journal heads across the pair.

`mailbox_seconds` is the union of queued-to-response-ready intervals using the
same interval reducer as house work metrics, rather than a sum that double-counts
concurrent requests. The observed wall number ends when the controller rereads
the completed receipt. It excludes client startup and polling and must never be
called fixed-client wall time. It is shown separately from response-ready time.
No model/provider, network access, runtime execution from an archive or external
action is involved. The optional runtime archive is only read, hashed and compared
against every complete `house/*.py` source body.

## Reproduction

```sh
python3 -m unittest tests.test_mailbox_controller_profile tests.test_home_mailbox_fairness tests.test_mailbox_live_profile -q
python3 scripts/mailbox_controller_profile.py --events 2000 --pairs 3 --rounds 10000 --runtime-archive PINNED_ARCHIVE --output NEW_REPORT.json
```

Use a new output name. The archive path is deliberately omitted from reports.
Fixture construction is outside timing and can take several minutes because it
makes real journal commits. The tool checks integer bounds before construction.
A semantic mismatch keeps the complete report, refuses both controlled targets
and exits with failure; existing output files are preserved.

## Failure retained

The first small run passed output equality, zero warm-read replay and one warm
write validation. Its mixed median response ratio was 5.681; its mailbox union
ratio was only 1.736, so the halving target failed even in that favorable case.
A subsequent combined test run caught intermittent output inequality. Fixing
Git's author and committer dates made all six tool controls pass. The changing
Git commit metadata, rather than event content, can change the write response's
journal head between seconds. The initial large run completed with all twelve paired read results equal,
but all three write results unequal. All warm reads applied zero events and
writes validated one. Its numerical response ratio was 21.710 and its union
ratio 6.476; **both targets were refused** because semantic equality failed.
That refusal is the retained failure, not an accepted speedup. Its emitted JSON
SHA256 is `191a65afb6efc6d2863bd94b30d41f9e13cbeae8744c9cda195d7be3b91349f5`;
its executed tool SHA256 is `1836f918e9ac40f2e73175ea20b8b7f572002a2d2811e2f69c0d50284eccca85`.
The sole differing command was `say`; the four read hashes matched in every
pair. Pinning Git dates repairs the comparison rather than ignoring the head.
No timing from these mismatched pairs can establish either target.

## Verification

All 26 checks in the reproduction command pass: six new controls plus existing
mailbox fairness and live-profiler checks. They cover real cold/warm dispatch,
zero/one event counts, alternating order, timestamp order, overlap-union math,
output-mismatch refusal with its report preserved, output overwrite refusal,
parameter bounds, and archive comparison without execution. The initial combined
run failed the semantic control; the corrected combined run passes. Syntax and
whitespace checks pass. No timing threshold is asserted in a unit test.

## Results and limits

The corrected run completed three alternating pairs over **2,003 events**. All
five complete command results match within every pair. Every warm read applies
zero events; each warm write validates one new event. Each baseline read replays
2,003 events and its write applies 2,004 including validation.

| Median across trials | Baseline emulation | Current emulation | Ratio |
| --- | ---: | ---: | ---: |
| Mixed-request median response, seconds | 4.370601 | 0.196685 | 22.221 |
| Union mailbox seconds | 7.557727 | 1.070597 | 7.059 |
| Receipt observation median, seconds | 4.371039 | 0.197168 | 22.169 |

Both controlled numerical targets pass, conditional on the semantic/count
controls. **Installed acceptance remains false.** These are mixed-request
medians, not a claim that every command or every arrival achieves that ratio.

| Pair | Baseline median response | Current median response | Response ratio | Union ratio |
| --- | ---: | ---: | ---: | ---: |
| 1 | 5.514718 | 0.196685 | 28.038 | 7.059 |
| 2 | 3.726372 | 0.191904 | 19.418 | 6.062 |
| 3 | 4.370601 | 0.257462 | 16.976 | 6.078 |

All 30 background jobs have the same hash; their elapsed range was 0.001937–0.029476
seconds for 10,000 SHA256 rounds each. The six corrected trials ran after the
26-check suite completed; host activity outside this process is uncontrolled.

Selected runtime archive SHA256:
`af3a466cfbf225db72f834afc89a0a5146cc8ddeb71dd5a6289f63f0eb30468a`.
All 73 module bodies match source. Source-module manifest SHA256:
`84d351c4aa0a081c448c59dc60165c58fd74ae9af823046831f97ce3defab639`.
Corrected tool SHA256:
`b9d9128ca167cc8dad44b20616be734f08dc17078fb2fa05ffeae07af77dceae`.
Corrected emitted JSON SHA256:
`110d1538ce87d1cf93d999e3781adedc8192884990a429b15f59816a8592ff46`.
Large generated journals and JSON stay outside tracked deliverables.

The following are actual receipt timestamps, not simulated elapsed times.
Pair order was baseline/current, current/baseline, baseline/current.

| Pair/mode/request | Queued Unix time | Response-ready Unix time | Observed Unix time | Events applied |
| --- | ---: | ---: | ---: | ---: |
| 1/baseline/read | 1795953894.918236 | 1795953896.414111 | 1795953896.414551 | 2003 |
| 1/baseline/status | 1795953894.947731 | 1795953898.024834 | 1795953898.026231 | 2003 |
| 1/baseline/rules | 1795953894.953762 | 1795953900.468480 | 1795953900.468895 | 2003 |
| 1/baseline/lesson | 1795953894.961437 | 1795953901.461170 | 1795953901.461761 | 2003 |
| 1/baseline/say | 1795953894.965074 | 1795953902.475963 | 1795953902.476529 | 2004 |
| 1/current/read | 1795953906.933272 | 1795953907.140049 | 1795953907.140631 | 0 |
| 1/current/status | 1795953907.142913 | 1795953907.318454 | 1795953907.318850 | 0 |
| 1/current/rules | 1795953907.322499 | 1795953907.519184 | 1795953907.519667 | 0 |
| 1/current/lesson | 1795953907.522325 | 1795953907.695376 | 1795953907.696011 | 0 |
| 1/current/say | 1795953907.700980 | 1795953908.019523 | 1795953908.020355 | 1 |
| 2/current/read | 1795953913.585356 | 1795953913.814600 | 1795953913.815393 | 0 |
| 2/current/status | 1795953913.820072 | 1795953914.011976 | 1795953914.012591 | 0 |
| 2/current/rules | 1795953914.015461 | 1795953914.187849 | 1795953914.188264 | 0 |
| 2/current/lesson | 1795953914.190933 | 1795953914.367620 | 1795953914.368511 | 0 |
| 2/current/say | 1795953914.372803 | 1795953914.646676 | 1795953914.647148 | 1 |
| 2/baseline/read | 1795953920.664499 | 1795953921.770375 | 1795953921.771156 | 2003 |
| 2/baseline/status | 1795953920.667557 | 1795953923.258016 | 1795953923.258675 | 2003 |
| 2/baseline/rules | 1795953920.669922 | 1795953924.396294 | 1795953924.396817 | 2003 |
| 2/baseline/lesson | 1795953920.673258 | 1795953925.494746 | 1795953925.495156 | 2003 |
| 2/baseline/say | 1795953920.676140 | 1795953926.993632 | 1795953926.994052 | 2004 |
| 3/baseline/read | 1795953931.734403 | 1795953933.532161 | 1795953933.532704 | 2003 |
| 3/baseline/status | 1795953931.737808 | 1795953934.745930 | 1795953934.746481 | 2003 |
| 3/baseline/rules | 1795953931.740912 | 1795953936.111513 | 1795953936.111951 | 2003 |
| 3/baseline/lesson | 1795953931.744999 | 1795953937.960857 | 1795953937.961438 | 2003 |
| 3/baseline/say | 1795953931.747802 | 1795953939.342926 | 1795953939.344299 | 2004 |
| 3/current/read | 1795953943.622434 | 1795953943.837751 | 1795953943.838419 | 0 |
| 3/current/status | 1795953943.841492 | 1795953944.148269 | 1795953944.149193 | 0 |
| 3/current/rules | 1795953944.152873 | 1795953944.352813 | 1795953944.353468 | 0 |
| 3/current/lesson | 1795953944.355583 | 1795953944.613045 | 1795953944.613544 | 0 |
| 3/current/say | 1795953944.615950 | 1795953944.888227 | 1795953944.889878 | 1 |

The timestamps reconstruct the union calculation without double counting.
Clock ordering is checked for every receipt; a clock reversal refuses the run.
 No installed fivefold response improvement or halving of
live mailbox seconds is accepted by this report. The earlier installed-latency
report's unmatched-live-baseline limit remains: this controlled emulation cannot
manufacture historical timestamped receipts. It can show whether the hypothesized
mechanisms work under the stated synthetic workload. Real machine contention,
filesystem cache, instrumentation and clock stability remain possible noise;
alternation does not make the machine isolated.
