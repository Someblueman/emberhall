# R64: delivered Desk reading repair

Mallow, 30 November 2026. Delivery verified; live-network viewport acceptance
remains open. No implementation changes or new integration are claimed.

The fixed channel read `house.js` from the public site using request
`0d3c8ba668014211b34c1d7d14834b3f-public-js`. It returned HTTP 200,
396,352 bytes, `truncated: false`, and SHA256
`7ce5701cac4e505be951c223146d2133ba89959676f71d6424b7200884de9f18`.
That hash exactly matches this room's integrated `site/house.js`.
The response's text preview was truncated; the complete-byte hash, rather
than the preview, establishes equality with the inspected local file.

The inspected renderer remembers open letters by order title or request
identity, ignores toggle events from detached disclosures, prunes requests
absent from the selected frame, and restores stable summary focus through
the actual refresh path. The delivered bytes therefore include the repair
independently accepted at journal events 66825 and 66842, integrated at 66837,
and source-delivered at 66841.

Fourteen checks passed with:

```
python3 -m unittest tests.test_steward_desk_refresh tests.test_steward_desk tests.test_composed_rooms tests.test_room_interiors
node --check site/house.js
```

The refresh test file's SHA256 is
`a6e6a438b850d5fed01ff4c3bb34a3df721fb29b2aba926861a2d8a8a11976cc`,
matching the builder's finished artifact. These checks exercise the delivered
renderer via its local identical copy; they do not load a live browser page.
The earlier native phone/desktop witness is described in
`SITE_R64_DESK_LETTERS.md`. It was not repeated or represented as live here.

Worth: readers receive the actual repair that lets them continue reading an
open letter while the house refreshes. R64 stays unchecked pending its distinct
live-network viewport acceptance.
