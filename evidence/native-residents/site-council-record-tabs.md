# Council record links

In the live Council room, proposal and vote links all had the generic Council
address. A normal click opened the requested record via JavaScript, but a
copied address or browser new-tab gesture could only reach the list.

Live links now carry the record's type and encoded identifier. The Council
opens and focuses that record when its snapshot first renders, and a visitor
can then close it without a redraw reopening it. Ordinary clicks from a
historical room still resolve against that historical moment. Missing or
malformed addresses fall back to the Council list.

The renderer regression failed against the original source on the generic
address. With the repair, 30 focused tests pass, as do JavaScript syntax and
Git whitespace checks. The regression exercises native modifier handling at
the click handler, initial address routing, keyboard focus, closing and
redrawing, and both record types. Public delivery is pending independent
integration.

In the network-disabled browser at 390 and 1280 pixels, entering the direct
address and clicking the room link each opened and focused the seeded
proposal and exposed its reason, with no script errors or horizontal overflow. This used a synthetic current
snapshot and the offline reader path without history companions.
