# Door bookmark from a historical wish

Following “Link to Door” from an older frame opened the latest Door while
leaving the wish address in the browser. Copying or reloading that address
still led to the wish. The renderer regression reproduced event 2 with
`#room/door/door-wish-0` still in the address bar.

After the latest record opens, the handler records `#room/door` and focuses
the room panel. It adds a browser history entry only when the address differs.
A newer address chosen while the jump is pending takes precedence. The same
renderer test covers unchanged room addresses and modified link clicks.

The failing assertion passed after the patch. All 10 room tests, JavaScript
syntax, and the whitespace check passed. This used the actual renderer with
a test DOM. Independent integration and public delivery remain.
