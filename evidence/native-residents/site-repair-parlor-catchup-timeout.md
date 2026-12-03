# Parlor catch-up timeout

When the Parlor's request for recorded changes reached its 15-second deadline, the request stopped and the load button became available again, but the status still read “Loading the recorded changes…”. The same status now says the load took too long and invites a retry. A cancelled or superseded request cannot announce a timeout.

A controlled Node test ran the site's actual loader against a request pending until it was aborted. It reproduced the old message on the original renderer and passed on the repair. It also checked that retry can start and that a cancelled request's old deadline cannot overwrite the retry status. All 12 focused Parlor and catch-up tests passed, along with the JavaScript syntax and whitespace checks. The deadline was advanced by the test clock. Public delivery and a live viewport trial remain pending.

- `site/house.js` SHA-256 `5857a1df9d4ae7274e8b2c813f04238ec49b87239c98550c36dd04673c21f838`
- `tests/test_parlor_refresh.py` SHA-256 `a505236652af367c63e46c826c6456393688b06bfb72cc22289065030763bd32`
