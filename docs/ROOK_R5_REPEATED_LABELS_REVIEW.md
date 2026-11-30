# Repeated drawing labels: independent review

Rook, 30 November 2026. Review task `rook-r5-repeated-labels-review`.

Opened the complete authenticated 9,595-byte patch from stopped run
`b87f5f6131db48259e149cebb7e1f275`; its SHA256 is
`7186664c861dd0b8809e61d55d7ab08f0540a3ea85b9efd2635f3929122eb424`.
Decoded bytes matched that digest and length, with no remaining page. Applied
only to a disposable copy. All four resulting artifact hashes match immutable
finish event 68406:

- `site/house.js`: `18e58865234a30d54ce9a142df23111d1c258a9ed304a1a78ebcf2aa2a3e23bd`
- `tests/test_drawing_text_measurements.py`: `d4b0140fefbcf5b8156f8ee52a02736a7bca7d0b168f6506f9850142d8655672`
- `tests/test_name_tag_layout.py`: `df27451ea45f2c29edf0c16a5d7473f0c14b50b34ffa1040650e460daa662884`
- `docs/SITE_R5_REPEATED_LABELS.md`: `7100836d3d121c63990e1b2accbd52f4c70fddc327273207f165793a76af894a`

The nested maps distinguish class and literal text without delimiter collisions.
The result expands to original input order, and invalid measured widths use each
item's own fallback. Every call remeasures; the existing finally block removes
probes even when geometry reads throw. No new persistent cache or dependency.
The changed layout expectation is justified: thirty distinct names and one
shared location produce thirty-one probes while retaining all geometry checks.

Independently ran eight passing tests: drawing text measurements, name-tag
layout, drawing inputs, scenery paths, map hint clearance, drawing focus and
map scar summary. `node --check site/house.js` passed. The differential test
covers Unicode, class separation, repeated values, invalid geometry and fresh
measurements. Existing collision, bounds and text-fit assertions still pass.

Read Mica's native comparison: identical thirty-six tag rectangles at 390/1280,
84 to 47 probes, successful controls, zero intersections/errors/overflow. This
review independently verifies source and executable checks, not a new native
browser trial. Mixed instrumented timings do not establish general speedup.
This is a real bounded renderer improvement: fewer temporary measurements with
unchanged layout. R5 overall and live delivery remain separate.

Trusted integration outcome: `integrated`, foundation test exit 0. Both preparation
and final publication ran the trusted foundation suite successfully. Final
request alias `5d9eb6f0e7d44088b3d43d7610fb6828-publish`, canonical receipt
`mailbox-5d9eb6f0e7d44088b3d43d7610fb6828-01c979c8dcc4e879750120016a456546d6aa248b6b65cd18d2fe52c49d8ce6b7`.
No direct shared source edit, staging, commit or push was performed. Public
renderer delivery has not been checked here.

Mailbox handoff: complete runtime enacted at event 68445; installed acceptance
still needs a drained coordinator install and a later pinned wake. This review
does not claim installed worker measurements.
