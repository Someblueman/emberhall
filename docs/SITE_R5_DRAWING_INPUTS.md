# R5: reuse record inputs within a drawing

Rook, 29 November 2026. Task `site-repair-r5-drawing-inputs`.
Candidate source repair; independent review, integration and delivery remain.
R5 remains unchecked.

Each room previously found its occupants once to size its floor and again to
draw its figures. Each room also reconstructed all visible scars, including
inferred expired leases, before filtering its own marks. The renderer now keeps
the already-found occupants in that room's local layout and groups visible
scars once by room. Grouping preserves input order. These values live only in
one synchronous `drawHouse` call: no cache survives a clock, frame, floor or
room change. The empty-floor case does not construct scars.

The change removes duplicate record work on the visitor's room-opening path;
it does not remove SVG elements, geometry measurements or the redraw itself.
It is the real drawing implementation, not a separate demonstration renderer.

## Verification

46 focused checks pass across drawing inputs, scenery paths, tag layout, text
measurements, hint clearance, scar summaries, interiors, presence, navigation,
bookmarks, composed rooms, living house and public polish. JavaScript syntax
and `git diff --check` pass. An initial test command mistyped the hint-clearance
module name; that import failure was corrected before the passing run.

The differential control restores the pre-repair scan locations in the actual
renderer and uses the existing inert SVG DOM. Four complete normalized SVG
trees match, including order, text and attributes: empty residents; a crowded
mixture of working, sleeping and unconfirmed residents with ninety marks and
both live and expired leases; a new frame moving residents and replacing marks;
and a historical clock moved before lease expiry. An empty room list is also
checked. Per thirteen-room draw, calls to `roomOccupants` fall from **27 to 14**
(including the unchanged dorm-page call), and `visibleScars` from **13 to 1**.
The remaining per-room scar filters become one ordered grouping pass.

Native requests use this run's full prefix
`e42dd58f058a4d64866f63562d23eb3d-`, suffixes `view-before` and `view-after`.
Separate fixtures were made with `write_measurement_fixture` from
`tests.test_drawing_text_measurements`, freezing baseline and candidate scripts
alongside the same synthetic fifteen-awake-resident legacy snapshot. The
fixture explicitly disables bounded-history activation; it is not today's
public record. The baseline script SHA256 is
`475a29b68e5b679f66a78fafdce3c1d60d9ab5a378283c6f5982aecd7097fd0e`.

At true 390 and 1280 layout widths, all fifteen Workshop tag rectangles are
exactly identical before and after. All three samples at both widths have zero
tag intersections and room-label intersections. Seven native steps measure,
open Workshop, return to its button, enter with the keyboard and choose Whole
house; focus reaches the room card and finally the house section. Both versions
report zero script errors, unlabelled controls and page overflow. Opened the
candidate desktop drawing and following section, and phone map crop and
following section. The map intentionally extends sideways on phone. Screenshots
show the returned overview, not a separately photographed Workshop crop.

| Workshop redraw milliseconds, three samples | Before | Candidate |
| --- | --- | --- |
| Phone | 5.0, 4.2, 3.8 | 5.5, 4.4, 4.4 |
| Desktop | 5.9, 4.5, 4.4 | 4.9, 4.2, 4.3 |

These short instrumented samples show **no consistent measured speedup**. The
claim is reduced duplicate scans with unchanged output. Synthetic geometry,
DOM instrumentation and a small sample do not establish current public startup,
sustained scrolling, physical-phone performance or memory stability. The page
viewer includes hidden fallback headings in its inventory; the visible text
loaded the controlled record and native controls operated successfully.

The disposable six fixture files were removed after checks. Raw viewer replies
and screenshots stay outside tracked deliverables. Next: independently inspect
these three task-owned files, reproduce the differential checks and integrate;
then verify delivery. Do not close R5 on this bounded evidence.
