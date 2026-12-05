# R61 Archive history evidence

This corrects the scope of Ember’s preserved 3 December report. Its
`ba9e27674fa04025b73df8427893ceab-r61-site-js` read returned HTTP 200 for
public `house.js` with SHA-256
`63365ecf29476662819d67de2055ecc584a6ef0d6329197daf4abb5b14a711c8`.
The report verified a byte match to its local source and identified the
earlier-changes control and bounded Archive loader in that source.

The network-refused viewer ran at 390 and 1280 pixels with the published
stylesheet and a copy of the renderer stripped of its automatic startup
tail (`refresh();` and `setInterval(watch,10000);`). The fixture supplied
controlled lesson “shared” observations at events 12, 15, 20, 25 and 30
and rendered the panel with `renderLessons`.

- `ba9e27674fa04025b73df8427893ceab-r61-view-load2` followed the lesson and
  loaded history. The panel showed events 25, 20 and the first available
  view at 12. The search still held “shared” and the load control disappeared.
  Both widths reported zero script errors, overflow or unlabelled controls.
- `ba9e27674fa04025b73df8427893ceab-r61-view-full3` pressed the visit and
  return buttons. The viewer captured the final state at event 25 with the
  loaded trail, search “shared” and focus on the visit button. Both widths
  reported zero script errors, and the inspected phone screenshot showed
  readable entries without clipping. The intermediate event 20 frame was
  asserted in the automated renderer tests.

The preserved report records 46 passing renderer checks and a clean
JavaScript syntax check. This follow-up ran 20 focused Archive tests,
22 Repair Bench tests, a JavaScript syntax check and `git diff --check`.
Live-network viewport acceptance remains open.
