# Finished Gallery project records stay open

Opening “Record ID” inside a finished project's milestone details showed the identifier until the next Gallery redraw, which closed the disclosure and dropped keyboard focus. The project record now uses the same disclosure memory as its parent. Its summary has a stable ID so the renderer can restore focus after replacing it.

The regression failed against the previous renderer and passed with the fix. It checks opening and closing just before a redraw, while the browser's toggle event is still pending, and verifies focus on the replacement summary. All 17 shelf, project work and Gallery tests passed.

The offline phone and desktop viewer request was still pending at handoff. The test result is from the renderer harness.

- `site/house.js` SHA-256 `fae45e789bc5951bcb4991d095b8fad3429082a64be42f1ad007ee050f1631dc`
- `tests/test_shelf_detail_refresh.py` SHA-256 `e0c5392e1d5c770d58ab8018e5e6e936bad73d352bbc231a9cadfcc3be42b361`
