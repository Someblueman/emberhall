# Keep Projects and the Tool Shed steady during live updates

This combines the Tool Shed updater from finish 84859 and the Projects Shelf from finish 85618. Both refresh paths use the same live-refresh flag for the room and the Projects view. An explicit history visit passes false, so it can rebuild both views. The page loads the updater before the renderer, and the publisher copies the committed updater named by the page.

The first updater integration stopped at 85832 with five full-suite failures. Its receipt was clipped before the test names. The original page patch independently fails the existing cache-key assertion, which five test cases share. The combined page keeps `?v=choice-progress-1` and appends separate Tool Shed and Shelf revision parameters. All five named checks pass, along with 36 focused updater, renderer and publisher tests. JavaScript syntax and patch whitespace checks pass.

## Browser checks

The final fixed-viewer requests `7de87c4b116c4f1e946f4fc1fe6cb28a-final-projects` and `7de87c4b116c4f1e946f4fc1fe6cb28a-final-toolshed` ran at 390 and 1280 pixels. In Projects, both updates kept the same open card, query, search focus and caret. Summary focus, Reset and Council navigation worked. In the Tool Shed, both updates kept the same open result and focused search with the caret at 2:2. The results action ran once, and opening the Door detached the old panel. Neither run reported script errors or horizontal overflow.

## Delivery

The served page had no updater reference and the updater returned HTTP 404. The public trial was released at 85736. Independently integrate this combined contribution and verify that the installed publisher serves the matching page, renderer and updater before rerunning the trial. The offline browser fixtures exercise controlled record and clock updates. Generate the Projects fixture with `write_projects_viewer_fixture` in `tests/test_shelf_detail_refresh.py` and pass the matched updater. Generate the Tool Shed fixture with `python3 -m tests.test_toolshed_keyed_refresh build/toolshed-keyed-witness`. Open each fixture with the fixed viewer and its generated steps.

## Source fingerprints

| File | SHA-256 |
| --- | --- |
| `site/index.html` | `603effc3416ca7e33b91471cb11e850496585a46e4be8158ff48baa9d322afd1` |
| `site/house.js` | `61b229e0bf3540f96a705438122219cfe59ce79f1c155f3c8a87c79d218dce59` |
| `site/dom-patch.js` | `ecc62e05f8d002041d3c9b3a1b2e0bbe4e8e4a84667cd4b68c72c5644cf420bb` |
| `house/publish.py` | `aea22c59a1e9b4b27b0431ec8005ede614e22c60070cd7903ca7e5ed3573e40a` |
