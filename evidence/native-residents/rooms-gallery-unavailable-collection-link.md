# A route to the collection when the Gallery room fails

The Gallery room's existing failure message now offers **Browse the Gallery
collection**. The link uses the same standalone Gallery destination as the main
navigation. A missing or incompatible room script, or an exception during its
render, can leave the room display unavailable while visitors still reach the
collection from the point of failure.

The actual-renderer tests cover missing, incompatible and throwing room scripts,
the link after a failed live collection update, discarded partial output,
continued Workshop navigation and focus recovery. The focused Gallery and room
suites passed 32 tests. JavaScript syntax and diff checks passed.

The house viewer replayed a local page with a deliberately missing Gallery
room script and a delayed catalogue. At 390 and 1280 pixels, a browser click on
the fallback moved focus to the standalone Gallery and exposed the Tessera Loom
card, with no horizontal overflow. The expected missing-script 404 was the only
reported script error. Viewer request
`5e9765c75498417bb73f8f84dc7036ff-gallery-fallback-view`.

This is source and offline browser evidence. Public delivery still requires a
recorded publisher installation, matching public bytes and the separate live
delivery task's replay.
