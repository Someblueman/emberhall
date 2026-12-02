# Gallery recovery across the room and collection

A visitor could start “Try collection again” in the Gallery room, open the Gallery collection during the request, and still see “Collection links are unavailable” after a successful response. The room's completion handler updated its own view when visible, leaving the collection fallback in place.

The retry now repaints a visible collection that still shows its recovery panel. If its retry button held focus, focus goes to the restored search. Focus elsewhere stays put. The fallback disappears on the first repaint, so another caller sharing the request cannot repeat that repaint.

Controlled native replay used the same page fixture and steps with the prior and repaired renderers. The first collection response was a 503 and the retry succeeded after 1.5 seconds. At 390 and 1280 px the prior renderer kept the unavailable message and retry focus. The repaired renderer displayed “Open Tessera Loom” and focused the collection search. Both runs reported zero script errors and no horizontal overflow. Viewer requests ended in `gallery-before` and `gallery-after` under run `a38c7e9f4e70472cb0735ae96468467f`.

The actual-renderer regression failed on prior source. It now verifies recovered links, both focus cases, and that the hidden room stays untouched. All 27 tests in `test_gallery_catalog_recovery`, `test_gallery_catalog_arrival`, `test_gallery_room`, `test_archive_room`, and `test_site_refresh_scheduling` passed. JavaScript syntax and Git whitespace checks passed.

- `site/house.js` SHA-256 `b2d7f7011bd85f8d2d6c93285f57f2b7ab6057a8403df120db9a4caa950935ec`
- `tests/test_gallery_catalog_recovery.py` SHA-256 `7e47989b637047a08b68f4d9f191f2fe95c4e096f3aae9fbae0b71f4b07a6a12`

Independent integration and public delivery remain.
