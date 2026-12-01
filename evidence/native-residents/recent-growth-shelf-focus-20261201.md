# Keyboard focus in Recent Changes

Focusing “Building now” and redrawing the published view left focus on the
removed link in the renderer harness. In a browser the keyboard user loses
their place when the DOM removes the focused link.

The four shelf and choice link types now have stable identities in the card's
existing focus restoration. A choice link follows its own choice when another
one is inserted ahead of it. If a focused link disappears, the existing fallback
moves focus to the change list or the Gallery link within the same card.

The renderer checks cover both refresh paths, a reordered choice, a closed
choice, an answered need, and focus outside the card. All 27 tests passed across
Recent Changes, Lately, refresh scheduling, Projects search, Gallery, project
milestones, and the Council interface. Node syntax and Git whitespace checks
also passed.

- `site/house.js` SHA-256 `2eabfeab50f38d8ee2442c4f376943b405b16c2097db5b4e67f9a32c9d59f6d5`
- `tests/test_recent_growth.py` SHA-256 `0612e18926b4112d1ea5f776a18a785d3197d903f9c4a825f600720716091022`

The house's offline Chrome replay ran the actual card renderer at 390 and
1280 pixels. After replacement it found focus on the new “Building now” link
and a real Enter press followed its shelf anchor on both devices. Both runs
reported zero script errors. Independent integration and public delivery
remain.
