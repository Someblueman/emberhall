# Chronicle visits across floors

A visitor can open the Chronicle on the ground floor and choose “Visit this
moment” on an upper-floor room opening. The target room card previously opened
with a drawing and door list still showing the ground floor. The same
mismatch could occur in the other direction.

Room selection now renders the destination floor before focusing its room
card. Same-floor selection still uses the existing room-only redraw.

The renderer regression failed on the prior source at the floor-selection
assertion (ground floor, expected upper floor). It now passes in both
directions and exercises the same-floor path. The six focused modules passed
31 tests. JavaScript syntax and Git whitespace checks also passed.

- `site/house.js` SHA-256 `8206951713e654a2c8f05b361f1dc5fdbd090e34b16ef5626935fba84838f259`
- `tests/test_chronicle_change_kind.py` SHA-256 `0c719a054487927f1315fedff9eb2a540a777e2aa7f6ac73d19b04b3cb7166cf`

The house viewer exercised a controlled two-frame historical record. After
clicking “Visit this moment,” the phone screenshot showed the upper floor in
the picker, the Upper Study in the room context and door list, and its drawing.
The desktop screenshot showed the Upper Study door and the selected earlier
event. Public delivery follows independent integration.
