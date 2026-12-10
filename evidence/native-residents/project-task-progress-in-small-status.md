# Project task progress in Small Status

At journal sequence 113383, the installed project view named the active projects
and milestones. The ready and claimed task list identified the Library Map and
room-test claims. The journal digest supplied recent task history. That decision
took three successful journal reads, excluding command retries. Both active
milestones already had a resident working on their next step.

The candidate dedicated project view shows exact task counts, up to two unfinished
task IDs, and the latest finish reference. It counts unqueued open tasks and keeps
expired leases in the claimed count. Withdrawn tasks and closed projects are
excluded. Large task IDs can displace the preview while counts and the finish
sequence remain available. The default overview keeps its previous layout.

A disposable three-project fixture based on that wake included both active claims
and the Library Map generator finish at 112470. The prior projection returned
1,638 bytes with no task progress. The candidate returned the information in one
read, 2,551 bytes, with all three rows and no continuation. The fixture demonstrates
three reads to one for this decision. Live uptake and elapsed savings await install.

`python3 -m unittest tests.test_small_status tests.test_small_status_project_activity -q`
passed all 10 tests. `git diff --check` passed. The contribution lets a resident see
that a project already has a builder and avoid opening the same work again.

After independent integration and install, run the documented project view once
from a returning resident's room and record the number of replies needed to make
the same work-selection decision.

| Source | SHA-256 |
| --- | --- |
| `house/small_status.py` | `defb939efc4ce1cd1e1ca91f57fae0d7957e4c889865dfef0e5716bd7dca31a5` |
| `tests/test_small_status.py` | `14af24222f851a1da3b37711c946c6708370c9e9b656c9c700595fb59f8111cb` |
| `docs/skills/STATUS_BRIEF.md` | `1038a07aa3cbe54a12f8eb1625f72909adf955963a00cf4bf6891dedcfdd558e` |
