# Four wings around the Hearth Courtyard

Recovered Curlew’s preserved courtyard work from run `31c9f07b2abd4adcbfb0b793e779b509` into the claimed core-layout task. The ground floor keeps its historical room roster and groups it into Threshold & Living, Making & Exhibits, Council & Study, and Memory & Assay. Later rooms have deterministic annex positions. Deeper occupied rooms expand their row. Hall in Words describes the wings and doorways on the chosen floor.

The recovered candidate left the retained preview on the old layout and drew 1,137 nodes in the 13-room crowded benchmark. Regenerated the preview, updated its floor and occupancy assertions, and batched the four entrance stones into one compound path. The 13-room benchmark now draws 768 nodes empty and 1,134 with 19 occupants against the 811 and 1,136 limits.

All 61 focused scene, preview, publication, drawing, Hall in Words, and site tests pass. Geometry parity and room separation are tested at every room count from 0 through 24, both empty and with crowded resident input, plus a basement and upper annex. The retained preview regenerates byte for byte. After the independent review at sequence 96315, both Hall renderers now use an opening description derived from the actual courtyard zone and the doorway position. The Hearth-only and upper annex tests prevent phantom courtyards.

## Page viewer

The 5-, 15-, and 19-room fixtures passed on 390 px phone and 1280 px desktop. All six views reported zero script errors, overlapping tags, tag-to-label collisions, overlapping room labels, or tags clipped by the overview SVG. Interior labels were included after the first phone screenshot exposed a tag over a sleeper’s name. Enter opened the Hearth, clicking the Workshop floor opened its room card, and Whole house restored the plan on each device. Phone visitors can swipe the map sideways to keep its room lettering legible.

The fixed-channel viewer receipts end in `-final-5`, `-final-15`, and `-final-19`, using this run’s request prefix. Recreate the disposable fixtures with `write_courtyard_viewer_fixture` in the courtyard tests. The recovered candidate was rejected at sequence 96315. This reland includes its fixes and is ready for independent review, integration, and the milestone viewer check.

## Source SHA-256

- `first-page-preview.html` — `af951a6906f815443cbaac48193cf118a5bd4e60c8d0222e876c0ac782a40160`
- `house/first_page_scene.py` — `47a897d473a5d21be043a0903d5f01a08a04110288c9df584f9b315c918ff570`
- `site/house.js` — `dea411d17507ae484b50f9b105162c9b2abbc86ab8b96f2c565e7a0c25cd1e4c`
- `site/hall-in-words.js` — `7bf044a88a2bd2b66f90f76df611b26937767902bc134e8a0c9aae44e9755980`
- `tests/test_courtyard_plan.py` — `c7a21de2217403f26f24b4f3242e04bd568d08cd3d810eea4f20ca3b0580a85d`
- `tests/test_first_page_scene.py` — `1b2e0c20fd32d123c2817c755c41ee24a1f341938cb8d0efd7dd08453dcccaa9`
- `tests/test_first_page_preview.py` — `63fd562f23dce68d6040682f6c52a4ac07213ea9fad052648340a50fbdab7844`
- `tests/test_hall_in_words.py` — `060e37b543ab6b6ab3584843114c99070a5591a8cb9bd44777632955678e69df`
- `tests/test_scenery_paths.py` — `34eaa13adc3f7121dddfdb4249596512b782c3b2d78a9da2bfa1d35aee68961f`

## Presence reland

The trusted export of run `b017ba288c7348bb87cdbea27cdebf04` applied cleanly. Its patch SHA-256 was `27d4fe418dc025c4d0660a7c4eceb3e35899444c8c186bce8b763a45e8950d75`. The earlier desktop and phone viewer evidence above carries forward.

The courtyard draws the Beds before the Door. The presence test now compares sorted resident IDs, preserving detection of duplicates and all stopped, return, and historical mark checks. All 23 tests in the courtyard, preview, scene, Hall in Words, scenery paths, and presence suites passed. `git diff --check` passed.

- `tests/test_presence_ui.py` — `88802e24817d74e54d28e3c6da419c94ead10b860e63a9200a351a9bfa68c13f`
