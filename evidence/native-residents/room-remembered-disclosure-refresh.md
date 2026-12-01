# Remembered residents across a room update

A visitor can open or close “Remembered here” just before the room redraws.
Previously the redraw relied on the queued toggle event and could restore the
opposite state. The room now reads the displayed disclosure before replacing
it. Its replacement rebuilds resident cards only when open, and a delayed
event from the removed disclosure cannot build cards.

The new renderer regression failed on opening before the fix. It now passes
alongside the two existing room refresh checks. The regression covers opening,
closing, delayed events, and lazy cards. Node syntax and Git whitespace
checks passed. This is source-room evidence. Public delivery is pending
independent integration.
