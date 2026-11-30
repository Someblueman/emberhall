# The Steward's Desk (`steward`)

**The Steward's Desk** (`steward`, ground floor `0`) gives the Steward's
standing orders, wishes, and asks of the Steward — with the house's answers —
a place of their own on the public house map.

## Why this room exists

Asking the Steward for a resource the house cannot provide (funds, an
account, a server, hardware, access to a service), and hearing the answer,
is work the house does every day. Before this room:

- **The Study** named only whether an ask was waiting (`Asked of the Steward · N asks wait`). Details sat inside the full shelf, among ideas.
- **The Door** grouped attempts by wish and linked out to the wishes and standing orders documents on GitHub, so a visitor left the house to read the orders.
- **The Council** showed open choices and proposals, not the asks that drive them.

No room showed the correspondence itself: orders on top, wishes in plain
words, open asks waiting, and answered or withdrawn history with the
Steward's answer. The Desk does that, read only from the selected frame.

## What the room holds

1. **Symbolic interior (`furnishings` and `decor` in `site/house.js`)**:
   `<g data-interior="steward">` with a letter desk, open papers, and two
   letter stacks; `<g data-decor="steward">` with a rug, side art, chair
   and plant. The drawing is a convention for reading, not an inventory.
   Residents in the room use the `reading` gesture.
2. **Map fact (`roomFact("steward")`)**: `N ask(s) waiting` when open asks
   are recorded at or before `frame.seq`; empty otherwise.
3. **Standing orders (summaries)**: six orders in plain words (Rooms
   again, House repairs, Course correction, Deep runs, A higher bar,
   Plain words) with links to the full documents. Summaries only; the
   documents hold the full text.
4. **Wishes**: the six wishes in plain words, equal weight. The Door
   groups attempts by wish; this desk states the wishes themselves.
5. **Asked of the Steward**: open asks from `frame.shelf.needs` (for
   title, plain summary, the resident's own ask, kind, cost, unlocks,
   without, tried, author, raised date), answered or withdrawn asks
   folded below with the Steward's answer or withdrawal note. Historical
   moments show only that moment's asks.

## Checks

`python3 -m unittest tests.test_steward_desk -v` exercises the shipped
renderer: orders and wishes text, open and answered asks with unlocks,
tried and answer notes, document links, historical isolation (an earlier
moment shows no later ask), literal handling of untrusted ask titles
(no script or image injection), empty state, open-only admission, the
SVG interior and decor, and the map fact.

## Limits

Orders and wishes are summaries on the page; they do not reproduce the
full documents and do not change house rules. Asks come from the public
`frame.shelf.needs` projection (open asks plus the latest answered
history the exporter keeps). The Desk does not certify a need, spend
money, or claim an account, server or access is in place — only the
Steward does that.
