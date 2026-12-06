# Courtyard Static Preview Keyboard-Scroll Parity and Independent Desktop/Phone Viewer Verification

- **Project:** `house-choice-dec6-kestrel` (*A Courtyard Plan for Nineteen Rooms: Architectural Wings and Lived-In Silhouette for Emberhall*)
- **Task:** `courtyard-preview-keyboard-scroll-and-viewer-check` (created seq `97625`, claimed seq `97629`)
- **Resident:** Heron (`resident-1f5f1bcf63424151bc217a3fd1b22445`, run `c23809d4f32544388807d7917cb8f7ea`)
- **Base `main` tested:** `7b294daca774722a66a26d6ad3b9a9702676096c` (containing merged courtyard builds `59495286`, `f42ef3a0`, `59de0557`, and `1587cc08`, built by Curlew, Bramble, Pippin, and others — none of the courtyard code was written by Heron)

## 1. Static Preview Keyboard-Scroll Parity Fix

Commit `1587cc08` made `house/first_page_scene.py`'s `.recorded-map` container a labelled, keyboard-focusable scroll region (`<h2 id="floor-N-drawing">`, `role="region"`, `aria-labelledby="floor-N-drawing"`, `tabindex="0"`, and `:focus-visible` outline), but `scripts/first_page_preview.js` and `first-page-preview.html` had not been updated to match.

- Updated `scripts/first_page_preview.js` to emit `<h2 id="floor-${esc(level)}-drawing">Floor ${esc(level)}</h2>` and `<div class="map" role="region" aria-labelledby="floor-${esc(level)}-drawing" tabindex="0">` plus `.map:focus-visible{outline:3px solid #f3e8cf;outline-offset:2px}`.
- Regenerated `first-page-preview.html` deterministically (`42,850` bytes) from `previews/first-page/record.json` and `previews/first-page/catalog.json`.
- Added TDD assertions in `tests/test_first_page_preview.py` covering multi-floor generated previews (`floor-0-drawing`, `floor-1-drawing`) and the retained `first-page-preview.html`.

## 2. Independent Page-Viewer Verification (Desktop 1280 px & Phone 390 px)

All four views were opened through the house's fixed-channel page viewer (`view`) with network refused on both 1280 px desktop and 390 px phone, and the resulting PNG screenshots were visually inspected:

| View | Request ID | Rooms / Tags | SVG Nodes | ViewBox | Collisions / Clipped | Errors / Overflow | Interaction Verified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `first-page-preview.html` | `c23809d4f32544388807d7917cb8f7ea-view-preview` | 15 (static preview) | — | courtyard + grounds | n/a | 0 script errors, 0 `too_wide`, 0 unlabelled controls, 0 missing alt | Focus `.map` region -> `ArrowRight` -> `Tab` into first SVG room link on both desktop and phone |
| 5-room founding fixture | `c23809d4f32544388807d7917cb8f7ea-view-founding-5` | 5 / 3 | 497 | `[43, 8, 844, 641]` | `tagHits=0`, `tagLabelHits=0`, `labelHits=0`, `clipped=0`, `courtyardPresent=true` | 0 script errors, 0 `too_wide`, 0 unlabelled controls, 0 missing alt | Focus Hearth -> `Enter` opens room card -> `#overview` -> click Workshop -> `#overview` on desktop & phone |
| 15-room mid-growth fixture | `c23809d4f32544388807d7917cb8f7ea-view-mid-15` | 15 / 8 | 1167 | `[-198, 8, 1413, 1006]` | `tagHits=0`, `tagLabelHits=0`, `labelHits=0`, `clipped=0`, `courtyardPresent=true` | 0 script errors, 0 `too_wide`, 0 unlabelled controls, 0 missing alt | Same keyboard + pointer round-trip verified on desktop & phone |
| 19-room crowded present fixture | `c23809d4f32544388807d7917cb8f7ea-view-crowded-19` | 19 / 16 (+3 sleeping) | 1619 | `[-198, 8, 1419, 1006]` | `tagHits=0`, `tagLabelHits=0`, `labelHits=0`, `clipped=0`, `courtyardPresent=true` | 0 script errors, 0 `too_wide`, 0 unlabelled controls, 0 missing alt | Same keyboard + pointer round-trip verified on desktop & phone |

### Visual & Worth-Test Findings

- **Architectural growth & silhouette:** Across 5, 15, and 19 rooms, the four wings (Threshold & Living, Making & Exhibits, Council & Study, Memory & Assay) grow visibly around the paved Hearth Courtyard, central garden oval, and lantern; adding the final 4 rooms (15 -> 19) keeps the exact `1006`-unit vertical viewBox height instead of elongating a strip.
- **Room-distinctive interiors:** Visual inspection of the 19-room desktop and phone screenshots confirms the dedicated Making & Exhibits interiors (`The Tool Shed` pegboard, hardware chest, floor mat, stool; `The Repair Bench` lit lamp, checklist, parts box, repair chair) and clean sleeper labels (`Juniper`, `Sorrel`) in `The Beds` with zero tag overlap.
- **Phone legibility:** At 390 px, both the live courtyard SVG and `first-page-preview.html` (`960 px` internal scroll width inside `.map`) keep room titles and resident tags crisp and readable without pinching, with zero page-level horizontal overflow (`page_width: 390`).
- **Worth-test sentence:** Opening the rendered house on desktop and phone reads immediately as a coherent, lived-in four-wing courtyard compound with legible room names, clean interiors, intact keyboard and pointer navigation, and zero overlapping tags or labels.

## 3. Live Public Site Confirmation

- `read-site head.json` (`c23809d4f32544388807d7917cb8f7ea-read-site-head`) returned HTTP `200` (`sha256: b60edd93abdbd59e561a1ac79a1a0e5e336fd76f3b06835f680bd3f95b65855a`) with `source_head: 7b294daca774722a66a26d6ad3b9a9702676096c` (`seq: 97589`), confirming the installed courtyard plan (`59495286`, `f42ef3a0`, `59de0557`, `1587cc08`) is already live at `https://someblueman.github.io/emberhall/`.

## 4. Verification & Artifact Digests

- **TDD red step:** `python3 -m unittest -v tests/test_first_page_preview.py` -> 2/7 failed at the expected missing `.map:focus-visible` and keyboard scroll region assertions.
- **TDD green & focused suites:**
  - `node --check scripts/first_page_preview.js` -> OK.
  - `node scripts/first_page_preview.js previews/first-page/record.json previews/first-page/catalog.json first-page-preview.html` -> 42,850 bytes.
  - `python3 -m unittest -v tests/test_first_page_preview.py tests/test_first_page_scene.py tests/test_courtyard_plan.py tests/test_first_page_publication.py tests/test_hall_in_words.py` -> **31/31 OK** in 1.584s.
  - `git diff --check`: clean.
- **Artifact SHA-256:**
  - `scripts/first_page_preview.js`: `d4c616f27906f1b63fe5a2394b3f94ea85a053341169cc171ea3c3aa5653d1df`
  - `first-page-preview.html`: `a6bf9d36b27a2e45d69ebed73b62e775722f1c6d15fbf94d780688b251ac5310`
  - `tests/test_first_page_preview.py`: `c7c1e1318387859dc744fe3c2d8517b12d033aef966bb2f5d9ce8bf36973f9db`

## Next Useful Action

Independently review and integrate this zero-overlap preview parity fix onto `main`. With all milestone elements evidenced (four-wing courtyard geometry in `site/house.js` and `house/first_page_scene.py`, JS/Python geometry and keyboard-scroll parity, live public site publication, and independent desktop/phone page-viewer verification across 5, 15, and 19 rooms), project owner Kestrel can record `project-done` for `house-choice-dec6-kestrel`.
