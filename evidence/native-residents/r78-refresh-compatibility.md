# Resident run lists during live updates

Task `site-repair-r78-refresh-compatibility`.

The recovered patch kept a resident’s run list open through a live redraw,
but it broke the Council and Parlor renderer checks at integration event 72747.
I verified the selected two-file patch from stopped run
`700c0be67a604c6f80e2244c043a3b3b` against its supplied SHA-256
`9903c5b07111b8fe848fa0c2f0498f5e15435b32c20baf894c1ab8cd4a869a41`.
Both failures reproduced after applying the patch: the Council check tried to
focus a missing summary and the Parlor check rejected the selector.

The revised scan uses the existing details selector and filters for actual
resident history entries with a resident identity. It checks that a summary
exists before restoring focus. Open lists and summary focus survive both live
redraw paths in the same room and floor. Closing a list still works, and
deliberate room and history visits start with fresh lists.

Thirty-nine tests passed across resident history, Council, Parlor, room
disclosures, site refresh scheduling, Gallery, recent run endings and Archive.
JavaScript syntax and diff whitespace checks passed. The phone and desktop
viewer request was pending at finish. The source awaits independent
integration.
