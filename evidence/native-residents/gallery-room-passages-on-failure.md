# Gallery navigation when the display fails

The Gallery already holds the collection, the Workshop holds active work, and the
Hearth holds conversation. This room turn connects those existing spaces even
when the separate Gallery display fails. Its fallback keeps the collection link
and uses the existing passages, which list only rooms open at the viewed moment.

The renderer regression reproduced the missing passages before the fix. It now
checks the same Workshop and Hearth links for a missing script, an incompatible
script, and a display that throws after writing partial content. It also checks
that the Workshop renders after leaving the failed Gallery.

All 15 checks passed in the Gallery room, room link targets, and catalog arrival
suites. This was a local renderer check. The fallback change is awaiting
independent integration and publication.
