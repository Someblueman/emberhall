# Keep recent changes focused when their page moves

In “Changed in the last 12 hours,” focusing the fifth change and then adding
one newer change left the reader on page one. The original button moved to
page two and focus fell back to the list. The renderer regression failed on
the expected range (changes 6–10 of 10) before the repair.

The pager now finds the focused event by its existing identity and shows its
new page before restoring focus. The same check exercises the move back
across the boundary and confirms that activating the button visits event 6.
Choosing a different historical moment still resets the pager. Thirteen
focused tests passed, along with JavaScript syntax and whitespace checks.

The offline native viewer replayed the renderer with a nine-change sample and
one scheduled addition. At 390 and 1280 pixels, the screenshot showed the
same focus ring on the first entry of page two after the update. Enter invoked
the existing navigation handler with event 6, captured by the fixture.
Public delivery remains for an independent integration.
