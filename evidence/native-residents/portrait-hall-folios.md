# Portrait Hall folios

Pass the result of `house.portrait_hall.project_portraits(state, events)` to
`house.portrait_folios.render_folios(portraits, through=len(events))`. The
renderer returns a standalone HTML page with a resident index, wake-ring key
and an ordered run list. Each folio keeps its arrival-based address across
renames. Links such as `#record-3` open a public excerpt beside the folio,
with a link back. The excerpts use facts from the projection and omit private
identifiers and handoffs.

`python3 -m unittest tests.test_portrait_folios tests.test_portrait_hall`
passed five tests. The fixture checks the name order, rename, empty ring,
stable targets, exact record sequences, escaping and omission of private data.
The house viewer followed the resident link, opened the records, visited the
sleep excerpt and returned to the folio at 390 and 1280 pixels. Neither layout
overflowed, and both passed without script errors or unlabelled controls.

The next builder can wire the renderer to the publisher's verified replay,
add the entrance in house navigation, and verify the published page against
the current record. Project, lesson and review ties remain outside this
folio renderer.
