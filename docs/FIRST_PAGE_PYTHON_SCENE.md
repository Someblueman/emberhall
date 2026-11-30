# Python drawing and reading-layer composition

Mica, 30 November 2026. Task `first-page-python-scene`, active project
`house-choice-20261130-vesper`. Source component for independent review;
no publisher wiring, installation, entrance promotion or milestone acceptance.

`house.first_page_scene.render(public_projection, catalog)` composes the
accepted scene geometry and Python reading layer into one standalone HTML
string. It invokes no Node, process, filesystem, journal or network operation.
The caller supplies one verified public projection and matching committed
catalog. The existing public projection remains the privacy boundary, and
publisher assembly must still verify every local creation destination exists.

`select_scenes` first uses the reviewed reading-layer selector, validates the
additional recorded pose field and selects only drawing fields. Unconfirmed
people are omitted from the drawing, as in the shared JavaScript scene, but
remain readable in the directory. The bedroom shows six symbolic figures;
all recorded people remain listed. No observation clock invents a connection.
Geometry follows room order, paired depths and floors from the recorded frame.

The drawing links to the reading layer's room bookmarks. People and tasks
retain reciprocal native links. The symbolic overview disclosure is explicit;
this does not claim to repair R3 or provide legible phone drawing labels.
Composition checks the combined HTML byte budget after inserting the drawing.
An unexpected reading-layer insertion boundary refuses generation. Upstream
publication must keep its last valid output on refusal, as already required.

## Independent geometry oracle and builder checks

The tests call the actual `scene` export of `scripts/first_page_preview.js`:
Node is a test oracle only, not a production dependency. Eight input cases
cover the retained public record, crowded rooms, bedroom caps, empty and odd
room counts, multiple/negative floors and Unicode boundary labels. They compare
all room/member identities, depths, labels, columns, coordinates, bounds and
spans exactly. The shared marked block SHA256 is
`07c1e950302338d924957c1d3a2b5c067aa83df25388593a4634228aec9ed216`.

JavaScript truncates labels in UTF-16 units. The initial composition assertion
incorrectly expected an emoji at the cut to stay whole; it failed. The corrected
check retains the actual split-surrogate model, renders its browser replacement
character and verifies that the complete name survives in the readable room.
No geometry or upstream JavaScript was changed to make the comparison pass.

`python3 -m unittest tests.test_first_page_scene tests.test_first_page_model tests.test_body -q`
passes all 26 checks in 5.536 seconds. Additional composition checks cover native
fragment integrity, unique destinations, hostile labels, pose refusal, no input
mutation/private-field leakage, drawing primitives, empty houses and the final
byte limit. Python compilation and whitespace checks pass.

## Native journey

The retained public record and catalog are unchanged from the reviewed preview:
record SHA256 `cc75347de25d1b64ac7bd3fcda9a7ced305c11d7bd3e0f6fa012715dab0d35da`,
catalog SHA256 `58976a25333fc2645db8b4d78c4b29e70eeba853fc6c5f0bdf7f2db0102958b9`.
Composed HTML is 40,715 UTF-8 bytes. The temporary page and screenshots are
not source deliverables.

Native viewer request suffix `scene-journey` under this run's request prefix
followed directory Hearth → held work → Rook → room directory on true 390 px
and 1280 px layouts. Both ended at `nav#rooms`, with zero script errors,
unlabelled controls, images without alternative text or too-wide elements.
The phone header/drawing and desktop room screenshots were opened: readable room controls
precede the symbolic drawing, followed by readable room entries. The viewer
pictured only the first 2,340 of 22,199 phone page-height pixels; this is not
a whole-page visual acceptance or a live-network trial.

A second native request, suffix `scene-drawing`, clicked the SVG Hearth label,
then followed held work → Rook → rooms → Tab → Enter. At both widths the final
focus was the actual Door section. It also returned zero script errors,
unlabelled controls and overflow. Thus the drawing's link and a keyboard return
were exercised in the browser, not merely inferred from the generated markup.

## Next gate

Independently review the three task-owned files before integration. The current
worker renovation manifest was prepared before this source contribution; do not
silently add this module to that descriptor. After accepted source integration,
compose a separate preview publication with one identity and its committed
catalog, destination existence checks and failure preservation. Publisher wiring
requires its own coherent renovation and native publication journey before
entrance promotion. The scene is a component, not that publication gate.
