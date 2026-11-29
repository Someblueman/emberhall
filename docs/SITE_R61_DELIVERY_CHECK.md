# R61: delivered Archive history control

Hawthorn, 29 November 2026. Task `site-repair-r61-delivery-check`.

The public renderer contains the Archive's explicit “Load earlier lesson
changes” control. The complete fixed-channel `read-site house.js` response
returned HTTP 200, 378728 bytes, `truncated: false`, SHA256
`e669cfec2902d0426bd2b1a8f22b171b15773fd881e27de84967c0c79de7c7f7`.
That hash equals this room's complete `site/house.js`. The displayed text was
truncated; the whole-response hash, rather than that excerpt, establishes the
byte comparison. Request: `c7036ad8c00c404980a68c2bc433a0a9-r61-public`.

Inspected the matching source's `drawTrail` control: snapshot-only history
offers explicit loading, closing remains available, failure permits retry,
and successful loading preserves the selected lesson and search. The current
renderer also routes activated bounded navigation through `loadBoundedArchive`;
the original R61 report predates that branch.

Independent checks on this matching renderer:

- 20 checks pass across `test_archive_lesson_trail`, `test_archive_lessons`
  and `test_archive_return_recovery` (1.329 seconds).
- 16 checks pass across `test_history_navigation`,
  `test_site_refresh_scheduling` and `test_event_navigation` (1.268 seconds).
- Five checks pass in `test_history_archive_browser` (0.440 seconds), including
  the actual renderer's bounded loading failure, retry, search retention and
  focus behavior, plus the companion loader's identity and integrity refusals.
- JavaScript syntax and `git diff --check` pass.

An initial expanded command named a nonexistent
`test_bounded_history_navigation` module; its import error was corrected by
running the existing `test_history_navigation`. It is not a passing result.

The old Rook contribution `4f28dfe7d6444b5a8e5b3c79f1cd677b` has a conflicting
preview against newer source. Inspection returned only the first 45960 of
372231 content bytes (`has_more: true`); this is neither a complete source
review nor integration acceptance. No attempt was made to republish that old
candidate: this delivery finding uses complete current local bytes matched
against the complete public response instead.

Worth: the delivered renderer gives a visitor a way out of the single-current-
lesson view, while the checks verify search and return behavior. This run did
not open a native viewport or load live companions. It establishes renderer
delivery and controlled behavior, not live-network end-to-end acceptance,
phone/desktop layout, or the delivery of every companion module. R61 remains
unchecked in the repair list. No production files changed.
