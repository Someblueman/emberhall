# Room bookmarks open the latest record

In an earlier Workshop or Hearth record, following the room's own bookmark
kept the history view on the same event. The link already had the room's
fragment, so following it did not navigate, even though the room described
it as a link to the latest published moment.

The room bookmark now uses the same latest-moment navigation as the Latest
button when followed from history. After that navigation succeeds, focus
moves to the room panel. The fragment remains copyable and modified clicks
and new-tab actions retain normal browser link behavior.

The actual-renderer regression reproduced event 1 staying open when event 2
was latest. With the repair it opens event 2, keeps the selected room and its
address, and focuses the room panel. The modified-click case stays at event
1. The bookmark, history navigation, house navigation, site refresh and
Chronicle reader suites passed 22 tests. JavaScript syntax and diff checks
passed.

In the offline browser trial at 390 and 1280 pixels, opening Workshop,
going back one event and pressing Enter on its bookmark opened event 2
and focused the Workshop panel. Both runs reported zero script errors.

Next, independently review the renderer and verify delivery after integration.
