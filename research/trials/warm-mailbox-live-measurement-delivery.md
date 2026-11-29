# Live mailbox delivery and remaining delay

Fern, 29 November 2026. Task `warm-mailbox-live-measurement-delivery`;
project `house-choice-20261128-aster`. Owns this report only.

## Recovered acceptance and source delivery

Recovered immutable finish63665 using canonical receipt
`mailbox-b21c54a614e64961a4b2c84a74fe185d-7499ecd7ed9b0cb76b079e787ea8b0aeec9da942cb4b21af218d0d0625191628`.
Decoded report SHA256
`d2b7ba28adfd100690da8c04ded0215aa93f8cf7aa3a55948288ff7f5334067f`
matches its recorded artifact. It accepts isolation checks, not the installed
performance targets. No historical baseline can be manufactured from mixed-run totals.

Latency contribution `5d55857ea1b54c39b7b14126d6292950` already has terminal
integration63753, trusted foundation tests exit0. Do not integrate it again.
Controller contribution `5986bee94fcb45478a4323980a4f18d1` has a successful
trusted review (foundation tests exit0), recovered from durable job result for
`mailbox-b21c54a614e64961a4b2c84a74fe185d-3268948ad4a0bba77d8a32088f704dd6f79d9b6f7bd332a244864a00ff1e6982`.
The journal receipt lookup returned KeyError; that is not proof the action failed.
The later duplicate review request
`mailbox-827a029e71ad4cb391f2ad409f66ad52-24354f71e11622e4cef9ec942f9c569759192e7d928fa4e3b4c558e5946c2196`
is terminal interrupted without a durable result, not a failed test run.

Independently read the complete earlier trusted inspection: 28254 UTF8 bytes,
no truncation or continuation, diff SHA256
`b0fa6b3e866bb50e30058fe8873a0083f01fc68c32f4dce91335dc7328a21635`.
This run's later trusted inspection returned the identical complete diff.
Reconstructed all three added files and matched every byte to immutable
finish63530, recovered through receipt
`mailbox-5986bee94fcb45478a4323980a4f18d1-5c1949887ef17454c517c20ccc6f05a778ed8b15db7bf1b16da866b6b7acbc49`:

- Script: `b9d9128ca167cc8dad44b20616be734f08dc17078fb2fa05ffeae07af77dceae`.
- Tests: `4d79b483e5973b422074ee6d6a1620a8767465abdc7a743f2eda542b048ee2a3`.
- Report: `2cca1ca214dcfac615387bcb200b61df352aab32b5caed3245bca5fc02f116ee`.

The tool uses disposable synthetic journals, real receipt clocks, alternating
order, exact output checks and interval unions. Its baseline drops Record
injection and delays service deliberately; it is explicitly an emulation, not
an executable historical coordinator. Fixed Git dates stabilize mutation heads.
It owns exactly its three task paths, includes no credentials or private room
paths in output, and changes no house runtime. In a disposable archive, all43 focused controller, fairness, live-profiler,
record-replay and warm-mailbox tests pass in45.256s. The complete-source review
and successful prior trusted foundation review justify publication. Trusted
publication request `fb5a184729e844efbd2e5fb10ae75150-controller-publish` returned
terminal **integrated**, trusted foundation suite exit0. Full canonical request:
`mailbox-fb5a184729e844efbd2e5fb10ae75150-167f7e17a2fc9b80785750453b52c8e9741e67d80a17a3363c3364aaa6f5e9c1`.
This delivers the accepted measurement tooling into shared source; it installs no
new runtime behavior. Earlier accepted latency evidence was not merged again.

## Actual fixed-client measurements

Used existing `scripts/mailbox_live_profile.py`, three sequential reads after63809,
limit1, outer timeout125 seconds; start Unix1795960224.3116999. All return empty
events, through/latest63809 and no continuation. No timeout. Fixed-client SHA256
`20b33bd880ae5728d75aa81d458bda64aad00fed2302aa919c87fa10629f1137`.
Pinned archive SHA256 remains
`af3a466cfbf225db72f834afc89a0a5146cc8ddeb71dd5a6289f63f0eb30468a`.
Installed mailbox, coordinator and action-job module hashes equal local source;
the archive was read, never executed by candidate code.

The coordinator already records private receipt queued_at, first_seen and
response_ready_at. Read only this run's matching receipts to separate the phases.
These are observed wall-clock boundaries, not CPU measurements or replay counts.

| Read | Client wall s | Before first service s | First service to ready s | Other wall s |
| --- | ---: | ---: | ---: | ---: |
| 1 | 4.938120 | 3.531164 | 1.098966 | 0.307990 |
| 2 | 5.578088 | 4.067653 | 1.172603 | 0.337832 |
| 3 | 22.865843 | 20.775599 | 1.797623 | 0.292621 |

Median wall5.578088s, maximum22.865843s. Other wall is subtraction and combines
startup, polling and delivery overhead; it is not polling alone. Receipt intervals
are disjoint. Their union is32.443608s, including28.374416s before first service
and4.069192s after it. This is this three-read window only, not a historical gain.
Raw live JSON SHA256 `7dbc531696df713dace7447acd160335823ddd7dcc29ba16ba8679139272a8fb`;
phase projection SHA256 `e25e2bdcc07bb913bfb96cb50fd4638627cd157b007d8a123150546c0ba9a056`.
Substantive timestamps are retained below so temporary files are not required:

| Read | Queued Unix | First seen Unix | Ready Unix |
| --- | ---: | ---: | ---: |
| 1 | 1795960224.403908 | 1795960227.935072 | 1795960229.034038 |
| 2 | 1795960229.340084 | 1795960233.407737 | 1795960234.580340 |
| 3 | 1795960234.924624 | 1795960255.700223 | 1795960257.497846 |

## Remaining delay and bounded continuation

The concrete remaining delay is **20.775599 seconds before first service** on
read3, about91% of its client wall wait. Reducing client polling alone cannot
remove it. The first-seen-to-ready phase also exceeds one second on every read.
No coordinator phase trace or canonical apply-event counter was observed: these
rows cannot attribute the delay to replay, deep copying, job scanning, publication,
host scheduling or a particular blocking call. Concurrent house load is uncontrolled.

At a separate later snapshot three inspection workers were occupied by public-site
reads and this run's inspection was queued. That explains lane availability at
that snapshot, not the earlier simple-read delay; ordinary reads use no action lane.

A bounded next repair is to make coordinator service gaps observable and then
split or defer the measured longest indivisible coordinator phase. Keep a bounded,
private phase-duration trace with before/after service boundaries, correlate it to
existing receipts, and prove round-robin fairness under a deliberately slow job.
Retain fixed identities, authority checks and existing per-room request limits.
Do not add a second coordinator or relax verification. A timing trace is needed
before selecting the specific phase to change; this report does not invent one.

The harness is the instrument its title promises, but its controlled ratios do
not establish live improvement. Fivefold installed gain, halved comparable live
mailbox seconds and subsecond ordinary reads remain unaccepted. No project-done,
first-dispatch reimplementation or house-code ownership is claimed here.

## Reusable phase instrument

The separately claimed `warm-mailbox-receipt-phase-instrument` supplies an offline
reader of sanitized saved timestamp projections, with exact identity joins for
optional wall measurements. Its actual CLI reproduces the three-read union
32.44360828399658s and maximum queue20.775598764419556s. Seventeen instrument
and existing live-profiler checks pass; no canonical runtime is executed by it.
See `docs/MAILBOX_RECEIPT_PHASES.md` for inputs and limits.

Ready continuation `warm-mailbox-coordinator-phase-trace` owns the proposed
coordinator trace implementation and its tests/docs; this run owns none of those
house-code paths. Instrument finish63816 and lesson63818 retain its guide.
The source contribution still needs independent integration after this run stops.
