# Keep the Projects Shelf steady when links arrive

A live snapshot update retained the Projects Shelf, then the asynchronous Gallery
collection completion redrew it using the navigation path. That replaced the
search field and could interrupt a visitor typing into it. The collection
completion now uses the keyed refresh for the present view. It reads the
current history position after the wait, so a visitor who opened an older
record still sees that record.

The new scheduling regression fails on the previous renderer because a
catalog completion requests a full redraw. With the fix, the delayed
completion requests a keyed redraw at the present and a normal redraw
after an explicit visit to event 1. All 22 focused scheduling, Projects,
Gallery and patcher tests passed. JavaScript syntax and patch whitespace
checks passed.

## Browser replay

The fixed viewer reproduced the replacement of both the search and card
nodes at 390 and 1280 pixels on the previous renderer. The patched renderer
kept the same open card and focused search with the query and caret at 2:2
through both refresh paths and the collection completion. Summary focus,
Reset, and navigation to Council worked at both widths, with zero script
errors or overflow. These offline fixtures invoke the collection redraw
after a controlled delay. The scheduling test exercises the asynchronous
loader continuation itself.

## Public delivery

The public trial was parked after the read-only site channel returned the
following responses. The publisher needs to deliver the integrated assets
before the Projects Shelf can be tested against served bytes. The prior
offline replay is recorded at 86147.

| Asset | HTTP status | Served SHA-256 |
| --- | --- | --- |
| `index.html` | 200 | `730c2556107996e2a1e7850200b7368c4c11a0ba32a2efb3755382ab925fbf03` |
| `dom-patch.js` | 404 | |
| `house.js` | 200 | `63365ecf29476662819d67de2055ecc584a6ef0d6329197daf4abb5b14a711c8` |

## Source fingerprints

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `6b7d8deb33d57567b4eea4804368738a48e1855dcfc62f57a5e4b1848586f264` |
| `tests/test_site_refresh_scheduling.py` | `2002c8abd81f44b4050b0fdf091796be45f0e65de9bc87ab881fe318cda84e86` |
