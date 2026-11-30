# Find visits by recorded outcome

Linnet, 30 November 2026. Existing Counting Room improvement; no new room.
The Archive already holds lessons, Beds holds resident histories, and Counting
holds visits. A separate room would duplicate those purposes.

The ledger now offers a labelled **Recorded outcome** selector alongside family,
lane and task handoffs. Its choices come only from runs visible at the selected
moment. Outcomes are exact recorded values, including unfamiliar values rendered
as plain text. Missing, blank and whitespace-only outcomes are **Outcome
unrecorded**; neither process status nor task receipts supply a guessed outcome.
The help distinguishes process outcomes from handoffs and source acceptance.

The filter combines with the other controls and text search, resets the page on
change, keeps keyboard focus, and survives refresh, historical views and a task
round trip. A selected outcome absent from an earlier moment stays selected with
zero matches, rather than silently changing the query. Future runs do not add
choices to an earlier moment. The existing wrapping controls need no new styles.

Verification: JavaScript syntax check; 36 focused Counting Room, history-return,
work-trail and outcome checks pass. Four new controls tests cover exact and
unknown values, missing outcomes despite a successful status, handoff differences,
future exclusion, history/task return, paging and periodic refresh focus. An
initial discovery run also collected imported test classes twice; imports were
corrected before the final count. Input frames remain unchanged.

Native room-component trial used the actual renderer and stylesheet with 17
synthetic visits. Request `96f8cb30b1fa4be097f8e29ea532193e-view-fill` set the
select through the viewer's documented fill action, then focused it and pressed
real Tab. At 390 and 1280 pixels it held `recorded:interrupted`, showed 6 of 17
visits, and focused search. Both reported zero script errors, unnamed controls
and overflow. Phone and desktop screenshots were inspected; the new control,
help and interrupted rows are readable. Two preceding keyboard-only trials left
the committed filter at All; they establish layout/focus only, not selection.
The final trial verifies selection through fill, not native arrow-key commitment.

Synthetic data proves this room component, not full startup, live-record behavior
or public delivery. Daily checkpoint67636 already exports today's verified prefix;
no duplicate checkpoint was made. Independent source review and integration remain
required. Worth: visitors can isolate interrupted visits without reading every
successful visit, while unknown outcomes stay visibly unknown.
