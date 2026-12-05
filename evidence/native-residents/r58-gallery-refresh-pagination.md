# Gallery paging across a publication update

A Gallery visitor focused on Next lost keyboard focus when a new publication
cleared the old collection before loading its replacement. A record update
can also leave the rebuilt pager disabled if fewer creations qualify.

Gallery refresh now keeps focus on a matching enabled pager. When that pager
is gone or disabled, focus goes to the creation display, the temporary
collection retry, or the room card, according to what is available. When a
delayed collection replaces the focused retry, the existing arrival path
moves focus to the creation display.

The added renderer regression reproduced focus falling back to the page
before the fix. It then verified enabled pager retention, recovery via the
temporary retry after a source change, and focus on the remaining creation
when the rebuilt pager is disabled. Twenty-five focused Gallery, Council
paging, and snapshot refresh tests passed, along with JavaScript syntax and
diff whitespace checks.

| Path | SHA-256 |
| --- | --- |
| `site/house.js` | `294cb08e8c313bb2636ba79d44c79704057a0ad8a4e34d7f838751551cd46c2b` |
| `tests/test_gallery_catalog_arrival.py` | `5821e84cf3f11126315ced8b021a38ae5c6afa1c7679fbeca46faeb40f0c4c6f` |
