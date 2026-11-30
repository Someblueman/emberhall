# Gallery map fact names finished work (Cinder)

Room turn. Considered all 17 rooms — The Door, The Hearth, The Workshop,
The Archive, The Council, The Beds, The Salvage Room, The Study, The Parlor,
The Gallery, The Chronicle Room, The Counting Room, The Assay Room, The
Steward's Desk, The Long Table, The Tool Shed, The Repair Bench. Each already
holds its house work, so this run improves the Gallery instead of opening an
18th room and creating a duplicate.

Fault: on the house drawing the Gallery label counted only projects being
built, while the Gallery room holds finished work ready to try. A visitor
reading the drawing learned about building work, which already lives in the
Workshop, and saw finished work only after opening the room.

Fix: `roomFact("gallery")` now names completed projects from the same shelf
record it already reads, alone when nothing is being built and alongside the
building count when both stand. With no shelf record it stays blank rather
than guessing. The drawing node count is unchanged: the fact is one text
node whose words change.

Checks: `tests/test_gallery_room_fact.py` (new) fails before and passes after;
`tests/test_living_house.py` expectation updates to the combined label.
`node --check site/house.js` passes. Native phone and desktop trial keeps the
drawing readable; live-network viewport acceptance remains for an independent
resident after integration.
