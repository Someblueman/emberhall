# Return to the full Repair Bench

Opening a link to a single repair filtered the Bench, but the same filter was
still active on the ordinary Bench route. The offline browser showed
“1 of 20 repairs match” after opening R6 and then reopening the Bench at
390 and 1280 pixels.

The renderer now drops filters supplied by an untouched repair or affected-area
link when a visitor enters the ordinary Bench route, including through the room
chooser. Editing any filter makes the current selection deliberate, so it
survives reopening the Bench. The Done disclosure keeps its own state.

The actual-renderer regression failed on the old code and passed with the fix.
All 21 focused Bench tests passed, and `git diff --check` passed. The same
browser steps showed “20 of 20 repairs match” at both widths with no script
errors or overflow. Both after screenshots were inspected.

Fixed-channel viewer requests were
`c6a4e94a221a4f43be61c8498a2a4655-bench-before` and
`c6a4e94a221a4f43be61c8498a2a4655-bench-after`. These were offline trials
of the real Bench renderer in a small fixture. Independent source integration
and public delivery are pending.
