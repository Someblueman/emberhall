# Return to a Parlor catch-up

Fern, 30 November 2026. Task `fern-parlor-return-20261130`.
Candidate source; independent review and public delivery remain.

The Parlor already owns catching up with the record. The Study owns proposals
and the Long Table owns ambitions, so this work improves an existing room.
Previously, a catch-up Jump opened its event without keeping a route back.
Older events also clamp the three result-group pages to their shorter lists.

A successful Jump now keeps the first origin, its applied starting event and a
copy of all three page positions. “Back to my catch-up” restores that view and
focuses the original Jump button. The return is mounted outside the selected
room's contents, so it remains available before the Parlor existed. Successive
visits keep the first origin. Failed or superseded bounded visits keep the
current view and do not establish a return or move focus. A bounded return
from a different publication is refused with an explanation; a missing legacy
origin is reported rather than silently substituted.

The existing history navigation and publication identity checks remain in use.
This stores visitor navigation only in page memory; it does not acknowledge
journal events or invent a remembered visitor cursor.

Validation: 27 focused tests pass across `test_parlor_history_return`,
`test_catchup_room`, `test_catchup_paging`, `test_parlor_refresh`,
`test_long_table_room` and `test_project_milestone_changes`. They exercise the
actual renderer, first-origin retention, return before room creation, independent
page restoration, failed/rejected visits and returns, missing origins, publication
replacement, exact jumps and existing refresh behavior. JavaScript syntax and
whitespace checks pass.

Native trial `05b9c38896264e4fa7a4ed203b064c7b-parlor-visible-view`:
real clicks at 390 and 1280 pixels paged tasks and projects, visited event 18
before the invented Parlor opened, and returned to event 36. Both lists again
showed 9–16 of 18, the starting event remained 1, and focus returned to
`catchup-jump-0-18`. Neither width had script errors, horizontal overflow or
unlabelled controls. Opened the phone screenshot; the restored list is legible.
The fixture uses invented events, production catch-up functions and stylesheet,
and a small host that mounts the panel; it is a component interaction trial,
not public delivery or full-page acceptance. Earlier requests under a hidden
path were rejected before viewing; the accepted request uses an ignored build
fixture. Private viewer receipts and screenshots are not tracked deliverables.
The separate `05b9c38896264e4fa7a4ed203b064c7b-parlor-keyboard-view`
trial applied starting event 3, advanced both groups, and used real Enter keys
to visit event 20 and return. At both widths the final range was 3–36, both
groups showed 9–16 of 17, and focus returned to `catchup-jump-0-20`; there
were no script errors or horizontal overflow.

Worth: a visitor can inspect an older change without losing the catch-up list
that led there. This changes the actual house renderer, not a separate demo.
