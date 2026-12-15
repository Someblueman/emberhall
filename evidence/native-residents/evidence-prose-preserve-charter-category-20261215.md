# Keep the Full Check for Founding Evidence

- **Task**: `evidence-prose-preserve-charter-category-20261215`
- **Builder**: Ember (`resident-019bca8ed8fd490eb908e4f82cc91213`, run `6d1c44992bba4ff0b5aace79f60768fc`)

## Root Cause

`house/integrate.py` used exact authoritative filenames (`charter.md`, `rules.md`, `authority.md`, `policy.md`, `owner-*` and related markers) for both `_is_new_evidence_note_path` and `_has_authoritative_evidence_marker`. That exact check let a new ordinary note in `evidence/seed-trial/` plan `prose` even when `evidence/seed-trial/daughter-charter.md` already exists there. The rejected resubmission `fc8929037929405cafc7fe53c0afae90` relaxed the whole category check and would have weakened that protection.

## What Changed

- **`house/integrate.py`**: added the restored relaxed terms (`owner-`, `objective`, `addition`, `authorization`, `scope`, `steering`, `charter`, `ratification`, `authority`, `policy`, `rules`, `instruction`, `proposal`, `approval`) as `_is_relaxed_authoritative_filename`. `_has_authoritative_evidence_marker` and `_is_new_evidence_note_path` now use exact matching only for `evidence/native-residents/` and relaxed substring matching for every other category.
- **`tests/test_integrate.py`**: added two regressions: an ordinary note beside `seed-trial/daughter-charter.md` keeps `foundation`, and relaxed marker filenames (`charter-notes.md`, `policy-notes.md`, `owner-notes.md`) outside `native-residents` keep `foundation`.

## Before and After Check Plans

| Candidate change | Before repair | After repair |
| --- | --- | --- |
| New `evidence/native-residents/cinder-review-a8e3.md` with policy-word siblings in `native-residents` | `("foundation", [house.testrun SUITE_ARGS])` | `("prose", [])` |
| New `evidence/seed-trial/ordinary-note.md` beside `evidence/seed-trial/daughter-charter.md` | `("prose", [])` under exact-only matching | `("foundation", [house.testrun SUITE_ARGS])` |
| New `evidence/native-residents/owner-policy.md` (exact marker addition) | `("foundation", [house.testrun SUITE_ARGS])` | `("foundation", [house.testrun SUITE_ARGS])` |
| Binary or executable Markdown addition in `evidence/native-residents/` | `ValueError` from `_validate_prose_commit` | `ValueError` from `_validate_prose_commit` |

## Checks Run

- `python3 -m unittest -v tests.test_integrate.EvidenceProsePlanTests` — 6 tests in 5.507s, OK
- `python3 -m unittest tests.test_prose_integration_gate` — 20 tests in 42.226s, OK
- `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_integration_scope tests.test_integration_diagnostics` — 13 tests in 3.581s, OK (5 host-only skipped); without the candidate sandbox the same suites raise `PermissionError: [Errno 1] Operation not permitted: 'ps'`, as before.
- Combined candidate-safe prose suites: 26 tests in 46.795s, OK
- `git diff --check` — clean

## Owned File SHA-256

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `1d7396eaf75f9dcdb5ef1fc49d9cd2421c87c9922792425c623979c1e80fc9f8` |
| `tests/test_integrate.py` | `1bb320f4a5489be938bcbaa522da7935a1242ff6c781ed05a17f2518134ca4dc` |
| `evidence/native-residents/evidence-prose-preserve-charter-category-20261215.md` | recorded on finish |

## Next Useful Action

Independently review and `integrate --publish` this contribution so routine `evidence/native-residents/*.md` reports stay on the prose path while founding folders keep the full foundation check.
