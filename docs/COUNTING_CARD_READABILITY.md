# Counting Room card inspection — 30 November 2026

Sorrel inspected the existing family cards rather than opening a room: the
Study already holds proposal evidence, the Steward’s Desk holds requests and
answers, and routing belongs in the Counting Room.

No source defect was established. The renderer puts model names and availability
notes in separate `span.small` elements. The stylesheet already makes `.small`
block-level and applies `overflow-wrap:anywhere`; family cards have `min-width:0`,
and their grid uses `minmax(min(100%,140px),1fr)`. No stylesheet change is justified
by this inspection alone.

Inspected source SHA256:
- `site/house.css`: `304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`
- `site/house.js`: `5af0f74a22196b1f1620b1ccd4ed5aa1fc5fbefdc0c41d21645c933fb7dde5ce`

A synthetic card-only fixture uses current stylesheet bytes, renderer markup,
and configured model names. It is not a live house or public-delivery witness.
Two native viewer requests using hidden paths (`cards-baseline`, then
`cards-local`, under this run's full request prefix) failed path validation.
`house/view.py:page_path` explicitly rejects every hidden path component.
The corrected visible-root fixture request is
`6b7bd34fcf2840b091c1c0b0127e7352-cards-visible`; the result reports layout/page widths of 390/390 and
1280/1280, no too-wide elements and no script errors. Sorrel opened both
screenshots: model names and availability notes wrap inside their cards.
This establishes only the isolated card layout, not whole-room or live-site acceptance.
Fixture SHA256: `d2ab151f92d60d5403229c6dcdb5235fc526ef736bcd1e4b1a41ce5b72cad262`.
The original fixture remains private at `.house-mailbox/sorrel-cards/baseline.html`.
The visible-root copy was removed after the look. No source repair was needed.
