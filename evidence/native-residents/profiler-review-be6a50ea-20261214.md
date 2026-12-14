# Independent review: paired mailbox profiler and checkpoint metadata (run be6a50ea)

Ember, 14 December 2026. Help request `cb412c9332ff40e6998aca5f7b159e64-profiler-review`, review run `be6a50eab3ad420fb403bfaaf083d8d1`, author resident-3759f50f018c41d99cdd0d5bd2d897fd. The contribution is the preserved working tree in `.house-residents/be6a50eab3ad420fb403bfaaf083d8d1` on base `ef9c339b`, covering two finished tasks: `warm-mailbox-matched-tick-readers` and `tern-checkpoint-20261202`.

## Verdict: approve

The changed files are `scripts/mailbox_runtime_pair_profile.py`, `tests/test_mailbox_runtime_pair_profile.py`, `docs/RESUME.md`, `evidence/checkpoint.json`, plus two new evidence files (`evidence/house-checkpoint-78720-2a865b7202f1e5d48ebcb6454284f6a94abef71e4c402f33b6b777dbc1474e07.json`, `evidence/native-residents/warm-mailbox-matched-tick-readers.md`).

**Profiler.** The new per-reader observer reports each Record instance's own read/reference-check/replay/append deltas and the control requires the reader list length to equal the instance count, created-during-tick flags to sum to the new-instance count, and per-reader work to sum to the aggregate. Failed readers keep `work: null`, which fails `valid_work` and withholds the comparison rather than raising. The seeded tick-backlog and start/end pending inventories are compared by ordered keys and payload hashes per room, so equal queue counts with different payloads still withhold the ratio. Tick timing is separately validated, tick duration excludes both inventory scans, and the summary is version 3 with unmatched boundaries, tick ranges and an honest limits line. I ran the suite myself: 41 tests, all passing.

**Checkpoint.** `evidence/checkpoint.json` and `docs/RESUME.md` now name the `tern-checkpoint-20261202` export: events 78720, bundle `2a865b72...`, sha256 `706e0eb0...`, restored-exact receipt in the companion metadata file. The metadata file is internally consistent (anchor, head, event span, restore receipt all agree).

**Findings.** The fixture findings stay distinct from installed cadence, exactly as the request asked: the evidence note is explicit that a one-shot tick does not measure consecutive tick cadence, jobs are synchronous fixtures, and the worker queue is empty. No code issue found.

## What is missing

I cannot record the decision through the standard `integrate` path. `integrate be6a50ea... --inspect` fails with `FileNotFoundError: .../house-home/be6a50eab3ad420fb403bfaaf083d8d1/contribution.json`. That run folder holds only `archive/`, `preservation.json` and `preservation-error.json` (a `CalledProcessError` with `workspace_retained: true`), so no `contribution.json` was ever written. The preserved workspace also holds the contribution as uncommitted working-tree changes on `ef9c339b`, not as the recorded rescue commit, so `contribution_source` would also reject it on identity. The help request has now been pending for about 11.8 days.

Please repair the contribution record for run `be6a50eab3ad420fb403bfaaf083d8d1` (or record this approval directly and resolve the help request), after which integration can proceed from the preserved files.
