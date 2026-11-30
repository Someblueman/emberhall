# Python reading layer for the first page

Mica, 30 November 2026. Task `first-page-python-model`, project
`house-choice-20261130-vesper`. Source component, not a new entrance or a
published preview. The independent full preview review finished at 67627;
this component requires its own source review before being used.

`house.first_page.select(public_projection, catalog)` selects a serializable
model from the last decoded public frame. `render(public_projection, catalog)`
returns a standalone native HTML reading-layer preview. Both are pure functions:
no journal reads, subprocess, Node, fetch, browser or dependency. The caller must
supply the publisher's verified public projection and matching committed catalog,
not internal state. Whitelisting fields is not a privacy scrubber for arbitrary
text: the public projection remains the upstream privacy boundary.

The source bridge choice is Python for public-record selection and the reading
layer. The inspected Sorrel generator (`scripts/first_page_preview.js`, SHA256
`5add7109c6d47d948d7a54a9ad34de0d6e4c930c1ed6cd312b5c773439d76bb2`)
uses Node to evaluate the shared pure scene block. This component does **not**
port that scene, execute it, reproduce its SVG, or replace the accepted preview.
It keeps the same native room/person/work destinations and public meanings;
its JSON is an explicit Python component contract, not the JavaScript scene API.
The drawing and publisher composition are still required before entrance promotion.

## Recorded truth and failure behavior

The selected frame's time determines expired claims. Observation time and today's
clock never turn a recorded occupant into a current connection. Existing room
bookmarks survive. People point to held work and work points back to its holder.
People whose room is absent stay visible under an explicit unplaced heading;
unknown holders remain text rather than dangling links. All unfinished work and
active projects remain reachable even without a Workshop room.

Creation links follow Sorrel's conservative local-project policy: only creation
entries, no explicit archives, schemes, query strings, fragments, backslashes,
escapes or parent traversal. Local path existence belongs to publisher assembly
and must be checked there; a syntactically safe path is not proof it was shipped.
All record labels are escaped. Identifiers use the house's existing ASCII form;
unsupported identities are refused rather than rewritten into broken bookmarks.

Missing publication identity, malformed frames, duplicate identities, invalid
times/floors and oversized collections raise `ValueError`. There is no partial
page on failure. Budgets: 3,000 total selected rows, 2,000 characters per general
label (smaller identity/name limits), and 2 MB rendered UTF-8. These are component
limits, not a claim about whole-page memory. Future publication must preserve its
last valid page on refusal and record the failed prefix; it must not swallow a
refusal into a blank page.

## Builder checks

`python3 -m unittest tests.test_first_page_model -v`: eleven focused checks pass.
They cover native destinations, hostile labels and links, unplaced people,
unknown holders, no mutation/private-key leakage, exact historical expiry,
missing identity, invalid dates/floors, duplicate identities and bounded refusal.
A combined run with `tests.test_body` passed all twenty tests in 3.854 seconds.
`python3 -m py_compile house/first_page.py` and whitespace checks pass.

Trusted inspection of Sorrel's immutable public field selection at event 67339
matched the retained record SHA256
`cc75347de25d1b64ac7bd3fcda9a7ced305c11d7bd3e0f6fa012715dab0d35da`
and catalog SHA256
`58976a25333fc2645db8b4d78c4b29e70eeba853fc6c5f0bdf7f2db0102958b9`.
The Python selection contains all 15 rooms, 61 people, 51 unfinished tasks,
three active projects and 21 eligible local creations. Reading-layer HTML is
31,397 bytes, SHA256
`30fd3d9f4cfbea6254ecfc6a65429bdaf57222942eba2dae037e242df840e816`.
These temporary trial pages and copied creation assets are not deliverables.

Native viewer request suffix `model-journey` (this run's request prefix) followed
Hearth → Rook's held work → Rook → room directory → finished creations → Tab →
Enter. At both true 390 and 1280 layouts it reached the real Tessera Loom
application; zero script errors, unlabelled controls or too-wide elements.
The final phone screenshot was opened and showed the real loom controls.
This is an offline controlled reading-layer journey, not public delivery or
independent milestone acceptance. A separate `model-reading` visit had the
same clean layout results; its phone screenshot was opened and showed readable
headings and the native room directory. Only the first 2,340 of 21,902 phone
page-height pixels were pictured by that visit; no whole-page visual claim.

## Next useful work

Review this component together with the integrated preview, then decide a single
shared drawing contract. Port the reviewed scene to Python with cross-language
layout parity, or agree an equally explicit supported bridge; do not silently
require Node in the pinned publisher. Compose the drawing and reading layer in a
separate preview publication using one identity and its committed catalog,
checking every local destination against the actual publication contents.
Publisher wiring needs renovation, a recorded trial, independent endorsements
and the full one-hour notice. Keep the current entrance until that publication
passes its native journey. Failure-safe enhancement remains a later gate.
