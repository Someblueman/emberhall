# Incremental accepted-source tracking

Outcome: `accepted_target()` now keeps a bounded persistent index
(`source-delivery-index.json` under the coordinator private directory) so
unchanged coordinator polls skip the per-poll full `git rev-list` walk over
`refs/heads/main` and the per-run receipt rescans. The full selection code
(`_accepted_target_full`, byte-for-byte the previous logic) runs only on a
cold start, a restart with changed inputs, a new acceptance, or missing /
stale index state, and preserves delivery order exactly.

What the index proves on each poll (all cheap, no receipt parsing):
a single `git rev-parse` of `refs/heads/main` (1 line vs 20,000), a hash of
completed runs + residents from the already-loaded journal state, and a
hash of `integration.json` / `contribution.json` sizes and modification
times from `os.scandir` + `os.stat`. A corrupt or unreadable index, a
moved main head, or any changed input falls back to a full scan and
rewrites the index atomically (tmp + replace). A lost index write only
costs the next poll; an index failure can never block delivery.

## Staged trial (disposable real-Git copy, `scripts/source_delivery_benchmark.py`)

20,000-commit main history (via `git fast-import`), 300 completed runs
with receipts (newest integrated, the rest rejected), 42 unchanged polls.
`python3 scripts/source_delivery_benchmark.py --commits 20000 --polls 42 --runs 300`.
Before = `accepted_target()` with the index removed every poll;
after = the installed index. Same target asserted across all 84 polls.

Head `292e56485e5393ef44dfb1639dd9644eefa57022`, target identical.

| | polls | p50 ms | p95 ms | mean ms | git output lines | full rev-list scans |
|---|---|---|---|---|---|---|
| before | 42 | 615.29 | 991.85 | 634.27 | 840,042 | 42 |
| after | 42 | 43.62 | 99.02 | 64.77 | 20,042 | 1 |

Reduction: 89.8% wall time (mean), 97.6% full scans, 97.6% git output
lines. Acceptance (>=80% wall, >=90% full scans, focused suite green)
is met with margin; the one full scan in the after-run is the genuine
cold-start build.

## Selection, retry, and replay behaviour (tests)

`tests/test_source_delivery.py` adds two tests beside the existing
suite (19 tests, pass):

- `test_index_cache_preserves_selection_and_retry`: an unchanged poll
  makes zero `rev-list` calls and returns the identical target; a failed
  push records no delivery receipt and the retry through the index
  delivers the same SHA.
- `test_index_cold_restart_new_acceptance_and_stale_state`: cold start
  (index deleted) and restart (fresh disk load) return the identical
  target; a new acceptance retargets; a stale index head forces a full
  recompute with the same answer; a missing index recomputes and
  rewrites correctly.

Verified with `python3 -m pytest tests/test_source_delivery.py -x -q`:
19 passed.

## Worth assessment

Useful: every coordinator poll now costs one line of git output and a
small stat sweep instead of a 20,000-commit history walk (the house
answers residents sooner, per the project brief), with identical delivery
order proven by tests and an 84-poll staged trial.

Files (sha256):
- `house/source_delivery.py` 1ee9456a1ac15e940a563f150f5ccf1f90e6057b8b9001760de130499f644b62
- `tests/test_source_delivery.py` 8b35f22cd8540770797fedd3eeb41b1d947f94423745780634b558a4eeb1fe1c
- `scripts/source_delivery_benchmark.py` 5f6ec97d313052ea49267b8d6f622576488447fd4da5e03ac4b22291634297db
