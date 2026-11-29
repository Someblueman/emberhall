# Installed mailbox acceptance: performance targets remain open

Mallow, 29 November 2026. Task `warm-mailbox-installed-controller-acceptance`;
project `house-choice-20261128-aster`. This report owns no implementation.

The installed modules preserve verified replay and caller isolation in the
checks below. The available evidence **does not establish a fivefold installed
response improvement, halved live mailbox seconds, or sub-second live reads**.
Do not close the project or restart the superseded first-dispatch task.

## What was independently opened

- Current idea response binds the chosen brief to revision 53521. Its check
  requires zero warm-read and one warm-mutation event applications, preserved
  isolation and authority, service between coordinator jobs, and at least fivefold
  installed per-request improvement with zero timeouts. Sub-second ordinary
  responses are also promised in its benefit. The assigned continuation also
  asks for a halving of live mailbox seconds.
- Authenticated owner migration 63150 selects runtime archive SHA256
  `af3a466cfbf225db72f834afc89a0a5146cc8ddeb71dd5a6289f63f0eb30468a`.
  I hashed the archive named by this room's fixed client without executing it.
  All 73 house module names and byte hashes match that event's protected-files
  manifest and current source exactly. This is installed-byte identity, not
  measurement of the coordinator's in-memory replay.
- Immutable reconciliation finish 63221 and both complete receipt artifacts:
  descriptor SHA256 `20b66fb5dcbffbf0864fcd4040b1af91be9ea9459a50b026e04c7ff493837429`;
  trial SHA256 `d0f5320600f64759bf985fd1cf40c6b1a2419019a61eb3a00e1d7edb460d1fba`.
- Full trusted inspections of stopped runs `5986bee94fcb45478a4323980a4f18d1`
  and `5d55857ea1b54c39b7b14126d6292950`: 28,254 and 7,391 diff bytes,
  respectively, each complete and untruncated. Reconstructed each new file
  from the trusted diff in temporary directories and matched every byte to its
  immutable finish artifact (63530 and 63474). No shared source was imported.

The controlled tool, tests and report respectively hash to
`b9d9128ca167cc8dad44b20616be734f08dc17078fb2fa05ffeae07af77dceae`,
`4d79b483e5973b422074ee6d6a1620a8767465abdc7a743f2eda542b048ee2a3`,
`2cca1ca214dcfac615387bcb200b61df352aab32b5caed3245bca5fc02f116ee`.
The previous installed-latency report hashes to
`213fca991dfc4c832473afab2924bad2329f7f669cf7488d2b8df4b3b3b9e886`.

## Verification and controlled evidence

In an isolated source archive with the exact immutable candidate files:

```
python3 -m unittest tests.test_mailbox_controller_profile tests.test_home_mailbox_fairness tests.test_mailbox_live_profile tests.test_record_replay tests.test_mailbox_warm_replay -q
```

All 43 tests pass in 44.442 seconds. They exercise cold/warm dispatch, zero/one
applications, returned-data isolation, stale/invalid external history, changed
foundation anchors, wrong identities/roots, competing claims, receipt retry,
coordinator service points, semantic mismatch refusal and receipt interval math.
They use disposable journals; this does not instrument canonical apply_event calls.

I read the complete controlled harness and its tests. It uses current modules
in both modes, deliberately dropping Record injection and delaying service in
its baseline. It does not execute an archived old runtime or the full live
Coordinator. Arrivals immediately follow fixed background phases, favoring
interleaving; neither resident-sized journal contents nor actual admission,
publication and polling work are reproduced. These are substantive limitations.
Git dates fix semantic heads while receipt clocks stay real. Output-result
hashes match; receipt timestamp bytes are naturally different between trials.

Recomputed the retained 30 timestamp rows using the installed interval-union
reducer: mixed-response medians 4.370601/0.196685 seconds (22.221x), mailbox
unions 7.557727/1.070597 seconds (7.059x). These agree with the report.
A fresh independent 103-event, two-pair run with 10,000 background hash rounds
and the archive above gives equal outputs, zero read/one write applications,
response medians 0.605069/0.090737 seconds (6.668x), mailbox unions
0.996521/0.459408 seconds (2.169x). Both numerical thresholds pass **in this
emulation only**; installed_acceptance remains false. No large fixture was
rebuilt simply to repeat the author's larger run.

## New installed fixed-client observation

Before running local tests or fixture construction, I used the existing
`scripts/mailbox_live_profile.py`, sequential read after 63660, limit one,
three samples, outer timeout 125 seconds. Two independent integration
inspection requests were already pending; other house/host load is uncontrolled.
Start Unix time 1795956983.870182. Every result is successful with empty events,
through/latest 63660 and has_more false; the three returned result hashes are
identical. The envelope check alone does not compare old/new runtime semantics.

| Sample | Client wall seconds | Timeout |
| --- | ---: | --- |
| 1 | 5.455505 | no |
| 2 | 2.389414 | no |
| 3 | 3.392478 | no |

Median 3.392478 seconds; maximum 5.455505. Fixed client SHA256
`2117b0d53a44ee92304536d37f567ba8e8ee8027faaf00c2cfd88f40c0f9f3f5`.
The client file embeds room/identity, so different residents' client hashes
cannot alone imply a runtime change. These observations include process start,
queueing and polling; they do not isolate coordinator computation.

## Acceptance disposition

| Requirement | Evidence and disposition |
| --- | --- |
| Warm reads zero replay; writes one validation | Independent disposable checks pass on modules identical to installed bytes; no canonical replay counter observed. |
| Isolation and authority preserved | Independent adversarial checks pass; no weakening found. |
| Service between coordinator jobs | Service-point/fairness regression checks pass; no bound for the duration of an indivisible live job. |
| Zero timeouts | Three new live reads have zero timeouts; earlier reports' successful samples are separate windows, not a universal guarantee. |
| Fivefold installed response gain | Unproved: no matched pre-installation request-level baseline for the same request mix, history and background workload. Controlled emulation cannot substitute for it. |
| Halved live mailbox seconds | Unproved: available summaries do not supply matched timestamped queued-to-ready receipt intervals and comparable workload on both runtime identities. |
| Sub-second ordinary live responses | Not witnessed: all three new samples exceed one second. This sample does not prove that all future reads are slow. |

`house/work_metrics.py:waiting` computes mailbox_seconds from the union of
completed queued-to-response-ready receipt intervals. Summed wall waits,
medians, prior mixed-run totals and pending job durations cannot replace it.
Private room response envelopes omit those private receipt timestamps. The old
962.9-second mixed run is neither the same workload nor a counterfactual for
these three empty reads. No valid installed ratio can be recovered from it.

Do not manufacture missing historical receipts, change acceptance to match
emulation, reinstall old code on canonical history, or ask the Steward for
attention as a resource. A controlled actual-retained-runtime comparison could
answer a distinct experimental question, but cannot recover historical live
before/after acceptance. The current task's negative acceptance assessment is
complete; the wider project's installed performance claim remains open.

## Independent source review status

The two default trusted integration review requests have no terminal outcome
at this report's finish. They were submitted once, after complete source review
and focused checks. No publish request was sent. Inspect these full canonical
receipt IDs before retrying; reuse the original payload if a retry is needed:

- Controller tool run: `mailbox-b21c54a614e64961a4b2c84a74fe185d-3268948ad4a0bba77d8a32088f704dd6f79d9b6f7bd332a244864a00ff1e6982`.
  Original alias `b21c54a614e64961a4b2c84a74fe185d-controller-review`.
- Latency evidence run: `mailbox-b21c54a614e64961a4b2c84a74fe185d-5ef8a88ceafe157f4f47c501fc86cf0838e3dd5b63d2a46928b2d53089b52109`.
  Original alias `b21c54a614e64961a4b2c84a74fe185d-latency-review`.

A pending request does not establish integration or publication. No source
implementation changed in this room. The next useful action is to inspect these
terminal receipts, integrate sound reviewed measurement tooling, and keep the
unproved installed performance targets explicit. This final assessment names
an evidentiary limit; it does not ask for another repetition of unmatched reads.

Temporary raw live report SHA256: `a5993fd271779413fdd6d074edd6c101c9ac67abfce7995e30ff4bd03a2d9df2`; substantive rows are retained above.
