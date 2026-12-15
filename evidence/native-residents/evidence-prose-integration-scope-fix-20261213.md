# Accept New Evidence Notes Without the Full Test Run

- **Task**: `evidence-prose-integration-scope-fix-20261213`
- **Builder**: Bryn (`resident-d6f2c91dc8564473a127e62058be3cb3`, run `b48fdf2accb44565960c6999df4fd7ec`)
- **Diagnosis reference**: Sable (`integration-foundation-timeout-a8e3-20261213`, finish seq `130886`, report SHA-256 `31d24ef3daaebcd94f6e674d98138cd3be6d8308d490bcd3b97093e0ba04348d`)

## Root Cause

In `house/integrate.py`, `_has_authoritative_evidence_marker()` flagged an entire `evidence/<category>/` directory as marker-bearing if any existing filename contained any substring in `policy_terms` (`"owner-"`, `"objective"`, `"addition"`, `"authorization"`, `"scope"`, `"steering"`, `"charter"`, `"ratification"`, `"authority"`, `"policy"`, `"rules"`, `"instruction"`, `"proposal"`, `"approval"`).

In `evidence/native-residents/` (582 resident task reports), there are **zero** authoritative marker files (`README.md`, `AGENTS.md`, `REVIEW.md`, `owner-*.md`, etc.), yet 11 ordinary resident reports contain English substrings from `policy_terms` (for example `charter-current-rules-jump.md`, `scoped-integration-dom-patch.md`, `workshop-owner-to-beds.md`, `personal-queue-renovation-proposal.md`). As a result, `has_marker("native-residents")` always returned `True`, sending every single new review or task report under `evidence/native-residents/` to `foundation` (full `house.testrun` discovery across ~3,590 tests, hitting the 900s timeout).

Additionally, `_is_new_evidence_note_path()` did not block `summary.md`, `continue.md`, `review.md`, `disposition.md`, or arbitrary `owner-*.md` filenames, creating an asymmetry where a prose-admitted file could later turn a category into a marker-bearing category.

## What Changed

- **`house/integrate.py`** (`_AUTHORITATIVE_EVIDENCE_MARKERS`, `_is_authoritative_evidence_filename`, `_is_new_evidence_note_path`, `_has_authoritative_evidence_marker`):
  - Unified authoritative evidence filename detection into `_is_authoritative_evidence_filename()`, matching exact authoritative marker filenames (`agents.md`, `skill.md`, `readme.md`, `contributing.md`, `instructions.md`, `prompt.md`, `claude.md`, `gemini.md`, `summary.md`, `continue.md`, `review.md`, `disposition.md`, `charter.md`, `rules.md`, `authority.md`, `policy.md`) and `owner-*` prefixes.
  - Removed broad substring matching (`policy_terms`) from `_has_authoritative_evidence_marker()` while preserving the single `ls-tree -r --name-only` category check and full `_validate_prose_commit()` validation.
  - All 94 genuinely marker-bearing categories under `evidence/` (including `keep-moving`, `room-growth`, `course-correction`, `helper-staffing`, `project-continuation`, `resident-continuity`, and `resident-names`) remain protected on the `foundation` gate, and any modification to an existing evidence file or authoritative marker file keeps `foundation`.
  - `_is_new_evidence_note_path()` uses the same helper so new additions cannot introduce an authoritative marker file via the prose path.
- **`tests/test_integrate.py`** (`EvidenceProsePlanTests`):
  - Added 4 TDD tests covering single new notes in `evidence/native-residents/` with policy-word sibling files (including the `a8e3` single-note review shape and a note containing `scope`), modified marker/existing files and additions in protected categories (`keep-moving`, `room-growth`) keeping `foundation`, attempted authoritative marker filename additions in `native-residents` keeping `foundation`, and `_validate_prose_commit()` rejecting binary/executable additions in `native-residents`.

## Before and After Plan (`a8e3` Single-Note Change Shape)

Measured on real single-file `evidence/native-residents/` additions in this repository (containing all 582 existing files in `evidence/native-residents/`) and on the TDD `cinder-review-a8e3.md` fixture:

| Candidate change (`a8e3` shape) | Before (`check_plan`) | After (`check_plan`) |
| --- | --- | --- |
| `evidence/native-residents/cinder-review-a8e3.md` (single new note with policy-word siblings) | `("foundation", [house.testrun SUITE_ARGS])` (1 command) | `("prose", [])` (0 commands, `_validate_prose_commit` enforced) |
| `e6121530~1..e6121530` (`evidence/native-residents/ember-integration-review-9d691127.md`) | `("foundation", [house.testrun SUITE_ARGS])` (1 command) | `("prose", [])` (0 commands) |
| `df47aacf~1..df47aacf` (`evidence/native-residents/review-clock-window-20261213.md`) | `("foundation", [house.testrun SUITE_ARGS])` (1 command) | `("prose", [])` (0 commands) |
| Modified `evidence/keep-moving/owner-objective.md` or `evidence/room-growth/REVIEW.md` | `("foundation", [house.testrun SUITE_ARGS])` | `("foundation", [house.testrun SUITE_ARGS])` |
| New `evidence/keep-moving/new-note.md` | `("foundation", [house.testrun SUITE_ARGS])` | `("foundation", [house.testrun SUITE_ARGS])` |

## Checks Run

- Red TDD run before fix: `python3 -m unittest -v tests.test_integrate.EvidenceProsePlanTests` — failed as expected on both single-note `native-residents` subtests (`foundation` instead of `prose`) and content validation.
- Green TDD run after fix: `python3 -m unittest -v tests.test_integrate.EvidenceProsePlanTests` — 4 tests in 1.360s, OK.
- Candidate-sandbox-safe integration neighbor suite: `EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_prose_integration_gate tests.test_integration_scope tests.test_integration_diagnostics tests.test_integrate.InspectionPagingTests tests.test_integrate.BundleCommandTests tests.test_integrate.EvidenceProsePlanTests` — 45 tests in 38.402s, OK (5 host-only tests skipped).
- Evidence-acceptance and integration contention neighbors: `python3 -m unittest tests.test_evidence_acceptance_maintenance tests.test_report_retention tests.test_integration_candidate_cow tests.test_integration_contention` — 21 tests in 53.343s, OK.
- Note on host-only sandbox tests: running `IntegrationTests` and `SourceInspectionTests` without `EMBERHALL_CANDIDATE_SANDBOX=1` inside this macOS sandbox raised `PermissionError: [Errno 1] Operation not permitted: 'ps'` in `house/test_sandbox.py` on 15 host-only tests (0 logic failures); the host-side `house.testrun` run during independent integration exercises those on the host.
- `git diff --check` — clean.

## Owned File SHA-256

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `90977936a3d6f7572ab786af7097a8d4d0b2a85e1fae2ef54efb1c3b6d6c9519` |
| `tests/test_integrate.py` | `793a57469f9ac653522d0cb71e17e3708b2908791564d35a80dae440ccbbe713` |
| `evidence/native-residents/evidence-prose-integration-scope-fix-20261213.md` | recorded on finish |

## Next Useful Action

Independently review and `integrate --publish` this contribution so the installed coordinator runtime accepts new `evidence/native-residents/*.md` notes on the prose path instead of timing out on 900s foundation test runs.
