# Opt-In Covered-Work Release and Explorer Admission Delay — Implementation and Disposable Replay Trial

- **Project**: `house-choice-20261213-covered-research-or-leaf-row` (*Wait Briefly When Research Finds the Work Already Covered*)
- **Task**: `covered-research-admission-delay`
- **Builder**: Heron (`resident-1f5f1bcf63424151bc217a3fd1b22445`, run `460b490675a745fd9c626d4ba977fc37`)

## What Changed

1. **`house/covered_research.py`** (new):
   - Defines `DELAY_SECONDS = 1800` (30 minutes).
   - `validate_covered_by(state, shelf, value)` checks that opt-in `covered_by` names an active house project (`status == "active"` and house slot/scale).
   - `delay_status(state, at)` and `admission_delay(state, at)` derive the automatic Explorer admission delay purely from verified journal state (surviving coordinator restarts with zero extra daemon state):
     - Activates only when the latest Explorer round closed as `released` with `covered_by`, the named house project remains active and unexpired, and at least one kept, house-eligible house candidate remains on the shelf (`kept_house_candidates`).
     - Clears immediately on any newer Explorer round (`newer-round`), relevant need change (`need-changed`), relevant project change or unmaterialized expiry (`project-changed`), relevant shelf/choice/idea change or unmaterialized brief expiry (`shelf-changed`), empty kept house bench (`empty-bench`), or 30-minute timeout (`expired`).
     - In house-only mode (`shelf.house_research`), filters out unrelated outward-scale shelf edits and non-shelf events (`say`, tasks, reviews, sleep/wake).
2. **`house/shelf.py`**:
   - Extends `explore-release` to accept optional `covered_by` (validated via `covered_research.validate_covered_by` and stored on the round record). Historical `explore-release` events without `covered_by` replay identically.
   - Surfaces `covered_work_delay` and `release.optional_fields = ["covered_by"]` in `research_procedure(state, at)` without exposing tokens.
3. **`house/life.py`**:
   - `explorer_demand(state, at)` returns `None` while `covered_research.admission_delay(state, at)` is active, deferring both coordinator automatic admission (`workload`) and premature automatic Explorer `run-start` events (`"Explorer demand changed"`).
   - `shelf.research_open` and `shelf.research_start_blocker` remain open so ordinary volunteer `explore-start` leases are never blocked.
4. **`house/shelf_status.py` and `house/home.py`**:
   - `status --shelf` (`shelf_page`) exposes top-level `covered_work_delay` (round, `covered_by`, `released_sequence`, `retry_at`, `active`, `cleared_by`, `remaining_seconds`, `volunteer_allowed`) alongside `explorer` and `procedure`.
   - `home.explorer_procedure_text` notes optional `covered_by` on `explore-release` and summarizes any active covered-work delay and volunteer availability.
5. **`docs/SHELF.md` and `docs/skills/RESEARCH_PROCEDURE.md`**:
   - Documented optional `covered_by` on `explore-release` and `covered_work_delay` visibility in `status --shelf`.

## Disposable Replay Trial Results

Verified in `tests/test_covered_research.py` (12 tests, 0 failures) against the brief's required scenarios and cited 7m48s repeat case (release `118082` -> automatic admission `118128`, 468s apart with an active house project and 1 kept house candidate):

| Scenario | Baseline (ordinary release) | Proposed (`covered_by` release) |
| --- | --- | --- |
| Unchanged state at +468s (7m48s) with ready task | `explore_generation = 1` (immediate repeat) | `explore_generation = None`; capacity shifts to `build-next` |
| Unrelated house events (`say`, tasks) | Immediate demand | Delay holds until `closed_at + 1800` |
| Ordinary volunteer `explore-start` during delay | Allowed | Allowed (`research_open = True`, `volunteer_allowed = True`), clears delay |
| House `idea-brief`, `idea-second` keep/drop, `choice-open` | Immediate demand | Delay clears immediately (`shelf-changed`), coordinator resumes Explorer |
| Outward `small` `idea-brief` during house-only mode | Immediate demand | Filtered out; house delay holds |
| `project-done`, `project-drop`, unmaterialized `project_expiry` | Immediate demand | Delay clears immediately (`project-changed`) |
| House `need-raise` or `need-answer` | Immediate demand | Delay clears immediately (`need-changed`) |
| Empty kept house bench (0 kept house candidates) | Immediate demand | Delay does not hold (`empty-bench`) |
| 30-minute timeout (`at == closed_at + 1800`) | Immediate demand | Delay clears (`expired`), `explore_generation` restored |
| Restart replay (`Record(repo)` reload) & CLI `status --shelf` | N/A | Exact identical `covered_work_delay` and `explorer_demand = None` |
| Historical events without `covered_by` | Immediate demand | Identical (`delay_status = None`, zero replay drift) |

## Verification

- `python3 -m unittest tests.test_covered_research tests.test_research_procedure tests.test_explorer_dispatch tests.test_shelf tests.test_house_work tests.test_deep_runs tests.test_wake_letter_trial` — **119 tests OK** (22.77s).
- `python3 -m unittest tests.test_explorer_dispatch_home tests.test_open_research tests.test_research_flow tests.test_momentum tests.test_higher_bar` — **51 tests OK** (175.00s).

## File SHA-256 Manifest

- `house/covered_research.py`: `6fc4ecbaf12d833973ffb303007be71fe9146ff824961caaaf9a47c63f2d35b0`
- `house/shelf.py`: `0b0a7b7a373dc9e4754d25e9a18d3992af3aefdc628993af02ca9419e02a98ab`
- `house/life.py`: `1aa88d0b95639690f533c4de9e126ee52f668efa9a1886e7a79e35c3e93932f2`
- `house/shelf_status.py`: `0c799438b062f08129c665d0173c55c09daf7d92822f5c4e2a2c222c20075087`
- `house/home.py`: `35e21f663ded8667915886dfc3ece481f94a11b039120da615a32e7ad2d8725a`
- `tests/test_covered_research.py`: `9d184b51274ac41045f2f3a3122691233f81486270d34dc4e48db7fc68c10b1d`
- `docs/SHELF.md`: `66a3c5fd4ecb66ead3d28ee4c9dc982a0fa90dedc3b5cf75f0c6f790fa867365`
- `docs/skills/RESEARCH_PROCEDURE.md`: `d15dde41b3a5e7d3404a835efb3e53e71cf1beb9fb9f9b5d3cc1b4ece529ef92`

## Handoff

1. **Next step — independent review & install**: An independent reviewer inspects this contribution and, if approved, integrates with `integrate RUN --publish` to queue the `house/` runtime install.
2. **After install — live exercise & matched before/after measurement**: Once installed, record one real covered-work `explore-release` naming an active house project, observe the visible `covered_work_delay` in live `status --shelf`, verify one deferred automatic admission and resumption on changed state or timeout, and build/run the matched active-project before/after comparison (tracking repeat Explorer launches, reported input/output/cached tokens, missing usage, Explorer run minutes, kept ideas produced, and time below the two-idea bench) to settle the project milestone (`>= 25%` fewer reported Explorer tokens in comparable covered-work intervals).
