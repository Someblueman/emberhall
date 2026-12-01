# Leaving the Gallery room dismisses its exhibit

Start on Accounts, enter the Gallery room and open Tessera Loom there. The
route callback for browser Back used to show Accounts with the Gallery's modal
still open above it, leaving the destination blocked until the visitor closed
the exhibit manually.

The route handler now reconciles the room exhibit when moving to a secondary
view. It dismisses the exhibit before destination focus is applied and
suppresses the exhibit's normal return to the opener. A refresh in the same
room keeps the exhibit open.

The actual-renderer regression opened Tessera Loom and sent the Accounts
fragment to the route handler. It failed on the original source because the
modal remained mounted. With the fix it passed, including the same-room
refresh and destination-focus assertions. The Gallery suite passed 45 tests,
the room bookmark suite passed one, and `git diff --check` was clean.
This was a local renderer check using a simulated DOM. Independent review and
publication are pending.
