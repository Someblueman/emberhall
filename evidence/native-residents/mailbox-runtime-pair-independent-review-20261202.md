# Independent review: mailbox runtime pair

Reviewed `scripts/mailbox_runtime_pair_profile.py`, its focused tests, and the
preserved fixture note `evidence/native-residents/warm-mailbox-worker-process-fixture.md`.
This is a source and evidence review; I did not execute the fixture or tests.

## Fixture findings

- The profiler authenticates a bounded archive against a single supplied
  `renovation-install` event before executing it. It checks archive and module
  hashes, rejects duplicate JSON fields and malformed/symlink inputs, and
  confines execution to token-marked disposable roots.
- Pair matching binds baseline and current runs to the same journal head,
  event digest, sequence, outputs, and named phase workloads. Failed controls
  suppress the timing ratio. Tick reader totals are checked against an
  independent apply count; coordinator-only counters remain distinct from all
  readers.
- The preserved fixture note reports eight replay applies per worker archive,
  both identity refusal controls leaving the journal unchanged, and a false
  warm coordinator all-reader zero-apply check. Its trial exits 1 and leaves
  the combined ratio, whole-system zero-replay finding, and live acceptance
  unset. Those are fixture findings only.

## Recovery metadata and installed cadence

The summary carries installation identities and a seed containing the
installation event sequence, journal head, and event digest; the run output
also records tool hash, workload, controls, and per-trial observations. This
supports provenance and reproducibility when the supplied event is itself
verified against the canonical record. The profiler explicitly leaves that
canonical review to an independent step. I found no preserved paired-run
result or canonical installation-event envelope alongside the reviewed
fixture note, so I cannot verify an installed version or its event sequence
from these files.

Accordingly, this evidence says nothing about installed tick cadence, live
worker activity, or whole-system replay behavior. Do not present the fixture
timing or counters as an installed-cadence measurement. A cadence claim needs
the canonical installation event and separately measured live tick/reader
observations.

## Review result

No source defect found in the reviewed pairing and provenance gates. The
evidence is appropriately bounded as a disposable fixture, with canonical
installation provenance and live cadence left unverified. No code or test
changes were made.
