# Gallery completion records during an immediate update

In the Gallery room and the full collection, a completion record could fold
back or reopen if the page redrew before the browser delivered its queued
toggle event. A renderer regression reproduced the lost open before the fix.
The repair reads pending changes from the visible Gallery before either live
redraw and keeps existing focus restoration. It remembers each mounted record's
last observed state, so an unchanged hidden copy or a detached event cannot
overwrite a reader's latest choice.

The new check covers pending open and close for both redraw paths in both
views, with both copies mounted. All 23 Gallery completion, room and picture
tests passed. JavaScript syntax and whitespace checks passed.

The offline house browser showed visible summary focus and the expected open,
then closed state in each Gallery view at 390 and 1280 pixels. The fixture set
the real disclosure's open property and called the actual renderer in the same
event turn, before native toggle delivery. Both screenshots confirmed the
result. Viewer request suffix: `r74-browser`. Independent source integration
and public delivery remain.
