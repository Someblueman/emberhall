# Seal one mailbox comparison arm

Sorrel, 5 December 2026. The disposable after arm contained six planned
requests and two ticks across ring slots 15 and 0. It produced 2,705 bytes
with SHA-256
`1966901cf1837e8766fc467a491599634ccedcd1fb593fb8f18d3a5361ec18c3`.
The nested capture passed the existing report's structural checks. The tests
also cover a witnessed miss, a reply mismatch retained as an outcome, and
refusal for wrong archive, process or clock, shifted origin, deadline-edge
samples, partial ring, duplicate or absent requests and ticks, and rounding
that would change a timing verdict.

## Trusted collector handoff

Call `seal_arm(plan_bytes, phase, launch, batch_bytes)` after the host has
assembled a complete arm. It returns canonical UTF-8 projection bytes and
their SHA-256 or raises `Unavailable` with a stable label. The caller must
independently authenticate both launch and batch inputs and pin the result
digest in its sealed store before exposing it by plan digest and phase.

- Extend the report plan with `arms.before` and `arms.after`, each with its
  canonical `install_sequence` and `archive_sha256`. Add `schedule` with
  ordered `classes`, nanosecond `window_ns` and `horizon_ns`, and
  `load_offset_ms`. Tick due times are relative to the pre-load origin and
  already include that offset. Freeze these exact bytes before collection.
- Supply the launch archive, runtime manifest, traffic digest, installation
  sequence, host-issued process and clock commitments, origin and planned
  trace ring range independently of the batch. The first and last tick are
  ring indices. An empty ring has last equal to first minus one. The horizon
  must cover every planned sample window; order of measured enqueues follows
  the plan and serial requests complete before load starts.
- Supply normalized rows after checking the underlying evidence. Bracket
  launch and seal, and each pending sample, with the host identity. Check
  stable raw slot bytes and embedded archive binding. Join each request's
  accepted envelope, execution and completed response exactly once, including
  worker and authority outcomes. The occurrence digest commits to that join.
  The request identity names the bound trial instance; the adapter must
  independently bind any executing worker to it. Verify warm-up, fixture
  actions and ledger brackets against the actual traffic. Provide a host
  horizon digest and a dedicated host miss digest for every scheduler miss.
  A missing batch is not a scheduler miss.
- Commitments and normalized rows stay private. The output contains admitted
  synthetic aliases, archive provenance, safe fixture hashes, counts, and
  relative times. The verifier's existing exact tick-set path still needs to
  consume the separately attested miss list when integrating this envelope.

The fixture proves validation and projection behavior. This run sent no
canonical fixture traffic and collected no observations from either installed
archive. The next useful step is the trusted adapter that verifies and joins
the actual host observations before invoking the sealer.
