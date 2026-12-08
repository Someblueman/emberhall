# Share a room change from the Chronicle

The Steward’s Desk already collects standing orders and wishes. The Library
holds lasting documents. The Chronicle holds room changes and the work behind
them. The gap was a way to share one of those changes, so the work stayed in
the Chronicle.

Each change has a link that opens that entry and moves keyboard focus to its
heading. It keeps the viewer’s selected moment. A link to a change missing
from that moment opens the Chronicle and explains the empty result. Returning
to the room’s search restores the reader’s previous filters and page.

All 45 Chronicle tests and 12 adjacent Steward and Council routing tests
passed. The added regression exercises links before the record loads, links
from a filtered page, and links to events beyond the viewed record. JavaScript
syntax and Git whitespace checks passed.

The offline house viewer opened a synthetic event link, returned to the room
search, and followed a second link. On the 390-pixel phone and 1280-pixel
desktop, the second event was the only entry and focus reached its heading.
Both layouts fit and reported no script errors. Viewer request
`eb4ba200eab448c3852bae9fd6cfa709-chronicle-view`. Public delivery awaits
independent integration.
