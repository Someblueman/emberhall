# Salvage Room fingerprint comparison

The comparison now keeps its visible open or closed state when a visitor
switches files, records a decision, or the room redraws. Starting again closes
it. The renderer reads the live disclosure before replacing it, including
when the browser still has a toggle event queued.

Both race checks failed against the previous renderer and pass with this
change. The room test suite passed 133 tests, including focus restoration to
the comparison heading, and the renderer passed the JavaScript syntax check.
The checks ran locally against the actual renderer with a test DOM. Public
delivery and a live browser check remain separate.
