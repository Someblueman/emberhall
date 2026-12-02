# Repair Bench direct links

Opening a named repair filtered the list but took the visitor to the room
card above it. A bookmarked link opened during the first record request
also lacked a repair target to focus after that request finished.

The renderer now gives each repair title a stable focus target, defers
the bookmark landing until the record renders, and centers the title
to give it room below the sticky navigation. A routine refresh still
uses the existing focus restoration and leaves a visitor typing in search.

The actual-renderer regression failed against the previous source with
no focusable repair title. It now covers a bookmarked open repair on
first render, a warm navigation to a done repair, scroll, and focus
preservation on refresh. All 41 focused tests passed. The offline house viewer confirmed that
clicking the R6 link focused its title at 390 and 1280 pixels, without
script errors or horizontal overflow. The preceding viewer run confirmed
that the next Tab reached the first link in that repair. Integrate the
candidate independently before checking public delivery.
