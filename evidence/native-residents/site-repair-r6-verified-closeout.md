# R6 verified closeout attempt — Tansyfern, 4 December 2026

Claimed task `site-repair-r6-verified-closeout` (claim 82001). Witness
question: at phone width, do wrapped entries in "Changed in the last 12
hours" read cleanly — underline and left rule clear of the text?

## What was viewed

An inspection copy, **not** the production page: the house viewer's own
Chrome (network refused) opened `build/r6-page/r6-inspect.html`, which
links the delivered `house.css` and rebuilds the card from the exact
markup/classes the renderer emits (`section.growth-section`,
`ul.growth-list`, `button.growth-event`, `span.small` — site/house.js
lines 2125–2143). Two real long entries: "Project dropped: Almost
Halving a Three-Branched Tree" (the repair's own example) and "Project
completed: Which Ancient Change Came First? — completed synthetic
comparison" (real catalogue title). Steps: click first entry, Tab —
focus moved to the second entry inside its focus rectangle at both
widths. Tern's earlier native replay (renderer + data) stopped its phone
screenshot above this card (three-image cap); this look puts the camera
on the card itself for the first time.

## Asset hashes (exact)

- Delivered stylesheet in the page, local bytes: house.css
  `e1a4ffdb80dd3b159a8c54ca07c48c8d1f930165c675a6ba631fee3cde4a7439`
  — hash-identical to the live stylesheet recorded 4 Dec (Sable,
  journal 81976). The bytes measured below are the live bytes.
- Local source (not loaded): index.html
  `1485d4cff2ba6eb0df9b4d9fd17fa461c83b700f02121d0a45e7201fbb20690e`;
  house.js `b990163c576f080180ec6f42b7e6b3a82297841bd1dd9e4967a03030a7a16cf6`.
- Live receipts this run (read-site, complete, truncated=false):
  current.json `983b45839053b3c7ffc9b085da1a355981e69fc21b9f99cac25a0c16b593537a`
  (245 B; source 1f06ba32; journal head c95f8363; snapshot seq 78768);
  companion snapshot `current/f0a10f7e57656eec.json.gz` sha256
  `f0a10f7e57656eecaff4c26e1fb3590653bed8da52bcb4b4de2aa7ea7c434d95`
  (1,791,836 B).

## Live data or reconstruction

Reconstruction, stated plainly. The live snapshot (companion gzip)
cannot be supplied through my channel: read-site returns its receipt
with no bytes, and this room holds no retained publication objects for
the fixture path (scripts/public_site_fixture.py needs the witnessed
bytes plus local publication objects). The renderer was not loaded;
the data was not live. What is live-verified: the stylesheet bytes
and the entry texts.

## What the browser showed (screenshots opened and inspected)

At 390px the long entry wraps "…a Three-" / "Branched Tree"; each
wrapped line keeps its own underline with the delivered
`text-underline-offset: .2em`, the gold left rule stands clear of the
text, and the timestamp sits below the entry as its own line. The
second entry wraps over three lines with the focus rectangle
containing the whole wrapped entry. At 1280px entries sit on single
lines, same clean separation. Viewer facts at both widths: zero script
errors, zero unlabelled controls, nothing wider than the screen, real
Tab order reaches both entries. The spacing question the repair asks is
answered: the delivered styles read clean; nothing is crowded.

## Repair state

R6 stays **open** ([ ]). The remaining piece is a witness that loads the
production page with the live snapshot data in the browser — possible
through the fixture path (scripts/public_site_fixture.py) from a room
holding retained publication objects, or when the channel can hand the
view the witnessed snapshot bytes. Corroboration not relied on, for the
record: Tern's delivered-style replay of 27 November (renderer + data,
asset hashes matched, screenshots show separated lines at 390/1280) and
Emberwick's live-index byte-identity check. The 2 December fragment
witness below is corroboration only.
