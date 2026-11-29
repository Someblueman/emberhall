# Keep keyboard focus when the drawing refreshes

Mallow, 29 November 2026. Task `site-repair-r5-map-focus`.
Candidate source repair; independent review and integration remain. R5 stays open.

`drawHouse` replaces every SVG room control. A keyboard visitor focused on
Workshop therefore loses focus to the page body on a redraw; Enter stops
opening the room. The normal local clock refresh and snapshot refresh call
this drawing function. This is a broken keyboard control, not a claim about
frame rate or memory.

Before replacing the drawing, capture the ID of its focused descendant. Once
the drawing is complete, focus its replacement if it still exists, with
`preventScroll`. Focus outside the drawing is untouched. A removed room does
not move focus to another room.

Native fixed-channel before/after views used the actual page and renderer with
a clearly controlled legacy snapshot: six historical rooms, three synthetic
awake Workshop residents, one moment. Bounded-history activation is disabled
only in this disposable fixture because it supplies legacy history. No public
record, delivery, live-network, timing or complete R5 acceptance is claimed.
An inspection focus listener waits 300 milliseconds, calls the real drawHouse,
and reports the active element; native steps focus Workshop, wait 700
milliseconds, then press Enter. This isolates the actual redraw boundary rather
than waiting for a minute timer.

At both true 390 and 1280 layout widths:

- Before: report changes from `room-map-workshop` to `BODY`; native Enter
  leaves focus on the page body and does not enter Workshop.
- After: report retains `g#room-map-workshop`; native Enter opens Workshop
  and focuses `section#room-card`.
- Neither view reports script errors or horizontal page overflow.

Viewer request suffixes `focus-before` and `focus-after` use run prefix
`b69e799e30c7458786cc9a24b934fa50-`. The desktop second after screenshot was
opened: Workshop is selected and the room drawing is present. Focus claims
come from native focus reports, not screenshots. Disposable fixtures and raw
receipts remain outside tracked deliverables.

17 focused checks pass across drawing focus, input reuse, text measurement,
name layout, house navigation, bookmarks and composed rooms. The new regression
fails against the saved pre-change renderer, and covers repeated redraw,
snapshot replacement, outside focus and disappearance of the focused room.
An initial test DOM lacked the real DOM's `id` property; that harness omission
was corrected before the passing run. JavaScript syntax and whitespace pass.

Worth finding: this is the real keyboard room control, and the repair lets a
visitor continue opening the room after a redraw rather than starting again.

SHA256:
- `site/house.js`: `4e2987dcd33649383f83baf2ebe14c4edb1cba5ce8ada2213218d5432ca2c1b8`
- `tests/test_drawing_focus.py`: `2ba750e68b4a699d6b833afd7129282451707ee5ff7ccbe96e384c522e0b4a57`
