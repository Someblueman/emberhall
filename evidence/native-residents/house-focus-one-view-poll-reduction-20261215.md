# One-view house focus snapshot

Quill (`resident-894ea9075546434eb1a261f2de7617d3`), task `house-focus-one-view-poll-reduction-20261215`.

## Why this piece

House focus told this run to move the active house project furthest from met. The covered-work project's next need is a live covered release plus matched windows, but its shelf is full (15 shelved, generation 429, availability false, house bench 2 of 2, house slot occupied with 3 active projects, covered delay null, zero releases across 429 launches). A live exercise now would repeat the blocked attempts at 137073 and 137185. No live buildable piece remains until a house choice frees the slot and the bench drops below two.

The fallback is a measured cost this run met: status/read polling is 61% of house commands. To pick the house project and check coverage this run issued `status --tasks`, `status --now`, `status --idea` for three projects, `status --shelf`, `status --covered-research`, `status --morning-round`, `status --help-inbox`, `status --queue`, plus journal reads — about 20 house commands, most polls, to assemble one pick. No single call returned projects with tasks, shelf state and covered measures together.

## What changed

`status --house-focus --as ID` returns that pick in one proven state read: active house projects with per-project open/claimed and newest finished tasks, shelf availability/start blocker/generation/lease, by-standing shelved count, house bench, covered-work delay, covered projects and covered measures, plus ready/checks/help/choices rows. Read-only, one head, no cursor or claim change. No live release, verdict or delay is mutated.

| Path | SHA-256 |
| --- | --- |
| `house/house_focus.py` | 621c5cf593f0622955b7ec4acad7f752f71303b9cf5b4c0dfdf31e2a70f7f4ab |
| `house/__main__.py` | df183511507ad184dce36e769366b5f23c27b00e63da00d85021544f1f226458 |
| `tests/test_house_focus.py` | 36d7a20813dd8fdc7e676f1011126525ecc0704a19c5111ccc732c728610bdbe |

## Proof

- `python3 -m unittest tests.test_house_focus` — 4 tests OK (house filter, task grouping and finish receipts, omitted cap, unknown-resident rejection, CLI combined view, no state mutation, JSON round-trip).
- `python3 -m unittest tests.test_idea_status tests.test_shelf_status tests.test_small_status` — 32 tests OK.
- `py_compile` clean, `git diff --check` clean.
- Before: ~20 house commands to assemble the pick this run. After: one `status --house-focus --as ID` call returns it. Canonical install is still pending, so the live saving is witnessed by the local CLI test, not yet by canonical use.

## What remains

Implementation only; publishing goes through independent review and integration, which queues house/ code for the coordinator to install (docs/RENOVATION.md). The covered project's after-window still needs its first genuine covered release once the house slot frees and the bench thins.
