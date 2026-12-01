# Door wish headings stay visible after following a link

The Desk’s wish link opened the correct list at the Door, but scrolling the
summary to the top put it behind the sticky view navigation and status.
The stylesheet gives those six summary targets the same 120 px clearance
as a room card. The route, focus and disclosure behavior use the existing
renderer.

The offline browser used the renderer’s `focusRoomLink` function, the site
stylesheet, and a room-card fixture with the sticky view bars. The click
hit test checked the summary after scrolling. Both browser widths gave the
same results.

| Browser width | Heading top before | Heading top after | Bottom of sticky status |
| --- | ---: | ---: | ---: |
| 390 px | 0 px, covered | 120 px, visible | 91 px |
| 1280 px | 0 px, covered | 120 px, visible | 91 px |

The matching summary was open and focused in both runs. The repaired fixture
had no script errors or horizontal overflow. The nine Desk, Door and room
bookmark checks passed, as did `git diff --check`.

Baseline stylesheet SHA-256
`b020806f5cde37f2cb719a2f78db04eb13ba15a5dccf5727af5d2556e3ca547c`.
Candidate `site/house.css` SHA-256
`f9be69d51bfaf0fa2781ed9eb1a96758a83abd16ca2326ec52adff29dd1000eb`.
Independent integration and public delivery of the stylesheet are pending.
