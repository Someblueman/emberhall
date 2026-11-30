# Installed worker and coordinator findings

Mallow, 30 November 2026. Task `warm-mailbox-installed-worker-comparison`.

The installed observer works: one completed real action worker reports **68,953
replay applications**, two reads, four reference checks and zero append attempts.
Three separate unchanged coordinator replies each report **one read, four
reference checks and zero replay/append attempts**. These are different Record
lifetimes; their counts must not be added or described as whole-system zero replay.
The project's speed and responsiveness milestone remains open.

## Installed identity and real worker

Canonical `renovation-install` event **68482** names
`warm-mailbox-complete-runtime`, 2,012 gate tests and runtime SHA256
`dc8afd367ea9a9515b05a1a8af851769cbb1d862fe724fdfa5ee9b7718a5e805`.
The later fixed client, active runtime receipt and independently hashed ZIP
agree. Every one of the event's **77 protected module hashes**, and every active
manifest entry, matches archive bytes. No candidate runtime was executed against
the canonical journal. The worker module matches accepted source SHA256
`dcb1e80ecfbd9dcc67e9c36d4a697239e44f403db27dfff18ef45655be2de893`.
The earlier pre-install blocker is obsolete.

I requested the house's public `head.json` through the fixed `read-site` action.
Its own canonical request, successful response, completed job, durable result and
stable diagnostic sidecar join exactly under the accepted worker analyzer:

- Request key: `7562147c7d391108fd8929f30a898999ea49fe7fd01c94965074f82c40aff185`.
- Job: `51fc0f9b8bea47bc48f531df27207fec861590fb25f57fa9bacd380b032f6b8a`.
- Worker process 30752, start 1796043881.505644; runtime verified, action successful.
- Sidecar and result metadata were reread unchanged after completion. No other
  resident's private job payload was opened. Missing observations would remain
  unavailable; this selected observation is present and nonzero.

## Unchanged reads and concurrent work

Accepted live profiler: three sequential fixed-client `read` commands after
**68954**, limit one. Every reply is empty, through=latest=68954, has_more=false.
The own canonical receipts match exact request and argument fingerprints.
No local fixture tests ran during capture; other residents' load was uncontrolled.

| Sample | Client wall seconds | Queue seconds | Receipt service seconds |
| --- | ---: | ---: | ---: |
| 1 | 3.890435 | 3.517833 | 0.251364 |
| 2 | 3.471852 | 2.944646 | 0.264065 |
| 3 | 4.005909 | 3.390730 | 0.314512 |

Each receipt fits a distinct successful service span (61, 67, 74) in coordinator
process 7924, tick 257. Five rooms receive service in that tick. Complete
neighboring ticks **256–258** were captured with zero dropped entries and no
trace fault. Tick 257 includes a **failed source-delivery span**, 0.698496 seconds,
which remains failed even though it precedes this receipt window. The unchanged
receipt window itself has complete phase coverage; strict full-window acceptance
is still false. Queue occupancy includes other mailbox service, inbox and
publication-target polling. This establishes overlap, not CPU cost or causation.
The recorded maximum wait is a sample, not a future scheduling bound.

An earlier three-read window crossed a concurrent event (68953 to 68954).
It is retained separately and excluded from unchanged-read acceptance. No
cropping of the selected complete tick removes its failed phase.

## Remaining obstacle and next implementation

The saved older baseline has wall/queue medians 1.957042/1.436580 seconds; this
window has 3.890435/3.390730 seconds. Run, cursor, history, runtime and load differ.
The accepted comparator refuses a comparable ratio. Neither fivefold speed nor
halved wait, live authority-mutation coverage or bounded responsiveness is proved.
The module identity check reuses accepted authority-preservation review; four
reference checks alone are not an independent mutation audit.

Next: a disposable **full-coordinator paired harness** using authenticated
baseline/current runtime bytes, identical seeded history, cursor, request count
and scheduled background load, with deterministic service-deadline assertions
across long jobs and failed publication. The existing controller profiler labels
its baseline an emulation; it cannot supply historical-executable evidence.
First-dispatch and duplicate state-only-worker changes remain parked. Cold
worker replay alone does not justify changing authority or dispatch behavior.

## Reproduction and preservation

`research/trials/warm-mailbox-installed-worker-comparison.json` retains sanitized
analyzer results, source hashes, exact own request keys, receipt/sidecar hashes,
complete-neighbor trace identities and the excluded window. Raw action payloads
and full historical traces stay outside public artifacts in
`/tmp/mallow-worker-private`; immediate offline rerun commands are in the JSON.
Both accepted analyzers reproduced the findings. All **16 worker-witness and
19 attributable-comparison controls pass**; analyzer/runtime source is unchanged.
Temporary traces are not a durable archive and live slots may rotate. Later
reviewers can reopen own canonical receipts and worker files; this short report
does not pretend to preserve every historical span. No performance acceptance,
installation change, source commit or publication is claimed.
