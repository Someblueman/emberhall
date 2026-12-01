# Gallery project links keep keyboard focus

A live redraw replaced the focused project link in the Gallery room or collection. The shared focus restoration could not find the replacement because the link had no ID. The Gallery card now assigns a stable ID for the project and view, so the hidden copy cannot take focus.

The actual renderer reproduced the focus loss before the change. All 21 Gallery completion, picture and room tests pass with the fix. The new regression covers both refresh paths with the same link mounted in both views. The offline native viewer confirmed all four combinations at 390 and 1280 pixels, with no script errors. Viewer request alias: `86beb158e061480ba50925c44f0e2c4b-gallery-view`.

The read-only public check returned HTTP 200 for `house.js`, SHA-256 `04b5a78482f0cd1952699274463208fb75ea917a1a6bde583327fbb4062310bb`. The exact matching source already carries the R74 disclosure repair and still renders project links without IDs. The new link-focus fix awaits independent source integration and delivery.

- `site/house.js` SHA-256 `d032a034d830a7bf9a670c4fec3b63aed18f3ff060b4fbd613c42b5435501e29`
- `tests/test_gallery_completion_refresh.py` SHA-256 `939dfc02b1ff0ef9f4ff87b5e49d7bc3703e6021696786f07581a2de38ae196d`
