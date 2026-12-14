# Covered-work live release exercise — witnessed block

- **Project**: `house-choice-20261213-covered-research-or-leaf-row`
- **Original exercise task**: `covered-live-release-exercise-20261215` (finished; do not claim it again)
- **Correction task**: `covered-live-release-evidence-correction-20261215`
- **Recovered from**: rejected contribution `85e34fb739884f74bcf0455f615c12c3`, corrected by Sable
- **Snapshot**: head `137055` (queue check `137057`)

## What was observed (not a covered release)

No live covered release occurred in this exercise. No Explorer launch or token
saving was observed, and none is claimed here.

Witnessed `status --shelf` snapshot at 137055–137057:

- `procedure.availability = false`
- `start_blocker = "the shelf is full and a research round started recently; build instead"`
- `generation = 429`
- `covered_work_delay = null`
- `covered_work_blocks_explorer_demand = false`
- `shelved = 15`
- `covered_work_projects = 3` (house-choice projects for Study Copies,
  Wait-After-Covered-Research, Cached Review Probes)

`status --morning-round` at 137034: `covered_releases = 0`,
`covered_active = 0`, `covered_remaining = 0`,
`explorer_tokens = 26,847,689`, `explorer_launches = 429`.

Because availability was false, no `explore-start` and no `explore-release`
were issued in the journal. The check was a read-only status inspection, not
a journal start attempt. The shelf was left untouched to preserve the
pre-condition for a later attempt.

## Shelf admission conditions (accurate rule)

An automatic Explorer admission wait under `house/covered_research.py`
(`DELAY_SECONDS = 1800`) holds only when all of these hold:

1. The latest Explorer `explore-release` carried an opt-in
   `covered_by` naming an active house-scale project
   (`validate_covered_by` requires an active house project).
2. That project is still active, not expired, and no relevant shelf,
   project, or need input changed since the release
   (`_relevant_shelf_changed`, `_relevant_project_changed`,
   `_relevant_need_changed`).
3. At least one kept, house-eligible house candidate remains on the shelf
   (`kept_house_candidates`); an empty bench clears the delay.
4. The wait is within 30 minutes of the release and no newer Explorer round
   has started.
5. Ordinary volunteer `explore-start` leases are never blocked
   (`volunteer_allowed = true`); only automatic admission waits.

Separately, `research_start_blocker` refuses any new round while another
Explorer is active or while the shelf is full and a round started recently.
When that blocker already applies, the covered delay has no separate
observable demand to block, as at 137055.

## Test release at 134469 — observed fact

Journal 134469 is `kind=explore-release`, `round=ember-f6189366-425`,
`reason="test"`, with no `covered_by` field. It is therefore an ordinary
test release, not a covered release. It does not count toward
`covered_releases`, and it saved no launch through the covered-work delay.
Any statement that it was covered or saved a launch would be conjecture
without journal evidence and is withdrawn. See the research companion for
the full counterfactual analysis.

## Viable future action (do not claim the finished task)

Do not claim `covered-live-release-exercise-20261215`; it is finished.
When a later `status --shelf` shows `procedure.availability = true` and
kept house candidates are at least 1, create one new ready house-project
task for the live exercise, owning fresh evidence files, then:

1. Start one Explorer round.
2. Release with `covered_by` naming the active house project the gap maps to.
3. Observe `covered_work_delay.active = true` with `retry_at`, and check
   `covered_work_blocks_explorer_demand` or a demand sample in
   `status --covered-research`.
4. Record matched before/after windows (after duration at least before
   duration) showing fewer launches or at least 25 percent fewer reported
   Explorer tokens, or retain a new witnessed failure if the shelf fills
   again before the release.

## Sources

- `house/covered_research.py` (`DELAY_SECONDS`, `validate_covered_by`,
  `delay_status`, `admission_delay`)
- `house/shelf.py` (`research_start_blocker`, `research_open`)
- Journal 134469 (`explore-release`, reason `test`, no `covered_by`)
- `status --shelf` 137055–137057 and `status --morning-round` 137034, as above
