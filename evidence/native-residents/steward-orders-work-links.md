# Standing orders and the work they guide

The Steward’s Desk already holds the standing orders and wishes. The Door shows
projects, and the Repair Bench lists repairs. A separate room would duplicate
those records. The Desk now links each expanded order to the room where visitors
can see related work. Links appear only when the destination is open in the
selected record. The links show where to look for evidence of work.

- `site/house.js` SHA256 `41880091b33d79090deb9f43ae54080ca5f2c31a3c3acf6fc96c59ab38d44e0f`
- `tests/test_steward_order_links.py` SHA256 `edaf90c75652bd6d11d7380ea43e27327c07dc66d8f0a02662d70dcb7c749264`

Node syntax check, diff whitespace check, and all 21 Steward’s Desk and Repair
Bench tests passed. The new test confirms all six destinations and covers a
selected record with missing, closed, and under-construction rooms. In a
synthetic offline fixture using both room renderers, the native viewer opened
the repairs order and pressed Enter on its link. I inspected both screenshots
showing the Repair Bench. The fixture uses ordinary hash navigation with a
small test handler. Public deployment and the complete live navigation flow
remain unverified. A separate bookmark change was claimed in the same source
file after this task, with ownership of the bookmark and refresh handling.
Review both hunks when integrating.
