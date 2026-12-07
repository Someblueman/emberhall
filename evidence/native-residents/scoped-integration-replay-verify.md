# Scoped-integration replay verification (Hawthorn, proof checks we can share follow-up)

Task: `scoped-integration-replay-verify` (project `house-choice-dec6-hawthorn`,
the next bounded piece of *Test What Non-Runtime Changes Can Break: Scoped
Integration and Honest Dependency Mapping*). Bounded replay-and-repair of the
affected-tests selector only.

## What was wrong

The selector documented an honest-dependency contract (name the path, run
only the tests that can break) but implemented the opposite, in two places:

1. `Graph.tests_referencing` expanded every literal mention through
   transitive importers (`found |= tests_for(hit)`). A house module that
   names `site/house.js` inside a documentation sentence (or as a bare asset
   name in a list) therefore pulled in every test that transitively imports
   it -- hundreds of unrelated modules. Measured on the worktree graph
   (431 test modules): `docs/skills/README.md` selected 260 modules,
   `site/house.css` 296, `site/house.js` 382.
2. `replay()` counted test-only commits (and doc/test-only commits) as
   misses: when no code changed, the code-only selection is empty by
   design, so the changed tests "miss" vacuously. The first 20-commit replay
   showed 2 spurious miss commits, both single-test changes.

## The fix (scripts/affected_tests.py only)

- `tests_referencing` now includes (a) tests that name the path directly,
  plus (b) tests that import directly a *defining* module: a house/script
  module stating the path as a standalone literal (data readers, glob
  roots), a test-support helper naming it (renderer stage harnesses such as
  `tests/house_page_stage.py`, where the path is split across literals),
  and -- for changed JavaScript that the harness executes -- a renderer test
  module whose runner the importer reuses (for example importing
  `test_steward_desk` to drive the desk renderer). Prose mentions and bare
  asset names in a list are documentation, not consumers; transitive imports
  through the house coordinator make a test depend on the code, not on the
  asset bytes.
- `replay()` counts a miss only when foundation code changed
  (`house/`, `scripts/`, `site/`, `tests/`) and the changed test would not
  have been selected from the code changes alone. The full selection always
  runs changed tests themselves (unchanged rule), so this is the honest
  per-commit question.

`tests/test_affected_tests.py` gained four guards: prose mentions do not
expand transitive importers, direct importers of defining modules are
selected, and the real-repository narrowings for `docs/skills/README.md`
(<= 5) and `site/house.css` (<= 60) are asserted.

## Measurements (worktree graph, 431 test modules)

| changed path | before | after | brief target |
|---|---|---|---|
| `docs/skills/README.md` | 260 | 5 | 250 -> at most 5: met |
| `site/house.css` | 296 | 50 | 286 -> at most 60: met |
| `site/house.js` | 382 | 181 | drops ~200 unrelated home/mailbox: related subset 25 -> 2; remainder are direct stage/renderer readers |

`site/study-room.js` (second JS asset touched by the window) selects 14.

Note: the `site/house.js` subset (181) is still large because direct stage
readers genuinely execute the renderer. The honest drop is the unrelated
`house.home`/`mailbox` transitive block, now at 2 in-selection modules.

## Replay 100 (command: `python3 scripts/affected_tests.py --replay 100`)

- **0 miss commits** (brief target met). 10 commits fall back to full,
  90 take a subset, median subset 183 modules.
- Before the fix the same window showed a median of 257 with a miss count
  dominated by vacuous doc/test-only commits; the 13 non-vacuous misses it
  then produced were all renderer-harness chains (repeatedly
  `tests.test_steward_order_links`, plus `test_seedhouse_room`,
  `test_workshop_search`, `test_salvage_house_copies`) -- all now selected
  through the direct-importer rule above. The zero is not obtained by
  re-bloating: `site/house.js` shrank 382 -> 181 in the same change.
- Ten full-fallback commits each name a shared/deleted/unmapped path in
  `full_reasons` (the selector's unchanged honest fallback); none is a miss.

## Checks

- `python3 -m unittest tests.test_affected_tests` -- 21 tests OK (17 kept,
  4 new guards).
- `python3 scripts/affected_tests.py --explain` on the worktree -- `SUBSET 1
  test module(s)`, exactly `tests.test_affected_tests`, with the correct
  per-path reasons.

## Files

- `scripts/affected_tests.py` -- SHA-256 `402f05262d317620895cba0adba69c5f3cb695d32ee3bda9b099d03d29f0c6a4`
- `tests/test_affected_tests.py` -- SHA-256 `4d51769438968fe7e9b353e347f773ce3d49aa595f59b77c84bca9e4e708f306`
- This evidence file (finish artifact).

No other files changed. In particular `house/test_scope.py`,
`house/integrate.py` and every `site/` file are untouched; the Hall in Words
combined-terms task (`site/hall-in-words.js`) is a separate owner's piece.
Remaining Hawthorn milestone work beyond this piece: expand `SCOPED_CHECKS`
beyond `site/hall-in-words.js` for the mapped non-runtime paths verified
here, and the independent installation/replay of this selector change.
