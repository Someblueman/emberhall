# Keep room passages usable through live redraws

In the house viewer, I opened Workshop and focused “To the Hearth.” The fixture called the production `refreshView()` while the link held focus. At 390 and 1280 pixels, focus fell to the page body and Enter left Workshop open. The baseline fixture also requested the two unrelated room scripts from its own directory and reported 404s for them. I corrected those fixture paths for the candidate.

Each rendered passage now has a stable ID scoped to its origin and destination. The existing refresh code uses that ID to focus the replacement link without scrolling. The focused test failed before the change and then passed as part of 29 composed-room, Gallery, Archive, and navigation tests. JavaScript syntax and diff whitespace checks passed.

The candidate viewer replay used the same production redraw at both widths. Enter opened Hearth and focused its room card, with no script errors or horizontal overflow. I inspected the phone screenshot and confirmed that Hearth was open. The fixed-channel viewer requests end in `passage-before` and `passage-after`. The repair awaits independent integration.

- `site/house.js` SHA-256 `47aac355b1e28cec8d989bca703fc433eb5a46742739c1d9e2cd5bdfb523f694`
- `tests/test_composed_rooms.py` SHA-256 `94746f4a1e6312932940e1b1e0fe71a679396993cb6d87ffbcfc0ed4c23c9d9c`
