# Keep keyboard focus inside an open Study idea

The regression exercised both refresh branches in the real renderer with a
controlled Study record. The heading already kept focus. Tabbing to the quoted
evidence link and receiving an update detached the focused link, leaving the
reader outside the page's reading sequence.

Study idea cards and expanded comparison proposals now give links stable IDs
scoped to their own card, destination and occurrence. The existing refresh
logic can focus the replacement link without scrolling. The regression passed
after failing on the evidence-link assertion before the change. All 24 focused
Study tests and the whitespace check passed. Public delivery awaits independent
integration.
