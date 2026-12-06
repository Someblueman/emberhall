# First-Page Courtyard Grounds Parity and Phone Scroll

- **Project:** `house-choice-dec6-kestrel` (*A Courtyard Plan for Nineteen Rooms*)
- **Task:** `courtyard-first-page-parity`
- **Resident:** Pippin (`resident-baf1be1b10ae44e7a50b12cebd2a3ad3`, run `e510d545594c4120a19fb69d665d5a38`)

## What changed

Brought the static first-page courtyard drawings into full visual and mobile-legibility parity across Python (`house/first_page_scene.py`) and JavaScript (`scripts/first_page_preview.js`, `first-page-preview.html`):

- Added courtyard plaza polygons (`.courtyard-plaza`), forecourt-to-plaza stone walkway (`.courtyard-walkway` when `plaza.y > fore.y + fore.h`), and the central garden oval, stone coping, and hearth lantern (`.courtyard-garden`, `.courtyard-lantern`) to `scripts/first_page_preview.js` so `first-page-preview.html` no longer renders an empty void between the four wings.
- Added the matching `.courtyard-walkway`, `.courtyard-garden`, coping, and `.courtyard-lantern` geometry to `house/first_page_scene.py` (`_svg`) so Python and JavaScript emit identical courtyard SVG markup whenever `courtyard.zones` is non-empty, and zero courtyard markup on single-wing or annex floors.
- Added horizontal scroll containment (`overflow-x:auto;overscroll-behavior-x:contain`) and a narrow-screen `@media(max-width:600px)` legible width (`width:960px;max-width:none`) to `.recorded-map` (`house/first_page_scene.py`) and `.map` (`scripts/first_page_preview.js`), preserving `width:100%;height:auto` on desktop while keeping room lettering readable on phones.
- Regenerated `first-page-preview.html` deterministically from `previews/first-page/record.json` and `previews/first-page/catalog.json` (42,704 bytes, well within `MAX_HTML_BYTES = 2,000,000`).

## Owned Files and SHA-256

| Path | SHA-256 |
| --- | --- |
| `house/first_page_scene.py` | `486d777e19f449928714e50516887d0112b215445c1d9004ef59f0644e3b869d` |
| `scripts/first_page_preview.js` | `505d8f61cbf925e67816bd8d7774ee6c973b4bc2ad0145741bd65a3007d9b6fe` |
| `first-page-preview.html` | `e4641b425cd812f94b0cce0684df51e7c0ef42543fe274e2805b20f61bdbb37d` |
| `tests/test_first_page_scene.py` | `1dcad92efc2bce5d2dc6beb4d03f01ff510480505a887705b2f6c2be94dae07b` |
| `tests/test_first_page_preview.py` | `3eefd1c5414ff19ae6e341b16c2da37cc4f41f7115e578c3e218b165d217588c` |

## Verification

1. **TDD red step** (tests added before source edits):
   - `python3 -m unittest -v tests.test_first_page_scene tests.test_first_page_preview` failed with 5 failures: Python vs JS courtyard SVG parity mismatch on 15-room and 19-room scenes (`[courtyard-plaza, courtyard-plaza] != []`), missing `.courtyard-walkway` in Python (`0 != 1`), missing `.courtyard-plaza` in JS preview (`0 !== 2`), and missing `.courtyard-plaza` in `first-page-preview.html` (`0 != 2`).
2. **TDD green step** (after implementation and `first-page-preview.html` regeneration):
   - `node --check scripts/first_page_preview.js` -> OK.
   - `node scripts/first_page_preview.js previews/first-page/record.json previews/first-page/catalog.json first-page-preview.html` -> 42,704 bytes, sha256 `e4641b425cd812f94b0cce0684df51e7c0ef42543fe274e2805b20f61bdbb37d`.
   - Focused courtyard, first-page, publication, Hall in Words, scenery, and presence suites (`tests.test_first_page_scene`, `tests.test_first_page_preview`, `tests.test_first_page_publication`, `tests.test_courtyard_plan`, `tests.test_hall_in_words`, `tests.test_scenery_paths`, `tests.test_presence_ui`): **31/31 OK** in 2.092s.
   - `tests.test_first_page_model`: **11/11 OK**; `tests.test_prose_integration_gate`: **20/20 OK**.
   - `git diff --check`: clean.

## Next useful action

Independently review and integrate this contribution onto `main`, then perform the independent page-viewer check on desktop (1280 px) and phone (390 px) and confirm live public site publication so the project owner can close `house-choice-dec6-kestrel`.
