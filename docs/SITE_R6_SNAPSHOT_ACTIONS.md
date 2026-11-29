# R6 snapshot-card action wrapping

Hawthorn, 29 November 2026. Task `site-repair-r6-snapshot-actions`.
Candidate stylesheet repair; independent integration and live acceptance remain.

The actual event 63556 snapshot at 390 and 1280 widths places “Explore what
we’ve made” immediately beside “Load room and project history”. The link
wraps around the button: its first words start on the right, while its second
line starts at the card’s left edge. The native phone screenshot shows two
separate focus-outline rectangles around the broken phrase. This is the
snapshot-only fallback in the existing R6 card, rather than the previously
repaired historical event list.

Only the direct Gallery link in `#recent-growth` changes: block layout,
content-sized width and a top margin. Event links and all handlers retain their
existing code. This also separates the Gallery link after a history list.

Fixed-channel public listing and compressed companion reads (request prefix
`141cb83fcefc4807b42778236b876e1a-`, suffixes `current` and `companion`)
both returned complete successful responses. `scripts/public_site_fixture.py`
verified the exact retained publication bytes and decoded event 63556 before
constructing the local replay. The snapshot and renderer remain identical
between trials; the candidate stylesheet is the only production overlay.
Listing SHA256:
`dd7e4fb52c41b88ca8b89d92a29fb3634b1dd9e90b1aa52be54f9ccaf86eb059`;
compressed companion SHA256:
`22ff6ffd5e203561df04a8d8aa39eaff18219a340f69f2730970e4fad3f59ede`.

Native requests `r6-before` and `r6-after` hide preceding decoration in
inspection-only copies to expose the actual card within the screenshot limit.
They preserve the card, its layout columns, text, controls and widths. A status
paragraph reports geometry after rendering without changing those controls.

| Width | Before: button bottom / link top | After: button bottom / link top |
| --- | --- | --- |
| 390 | 683.88 / 650.88 | 683.88 / 695.88 |
| 1280 | 666.06 / 633.06 | 666.06 / 678.06 |

The link changes from two inline rectangles to one block rectangle at each
width, with a 12-pixel gap after the button. Opened the paired phone images and
the repaired desktop image: the complete link and focus outline sit together
below the button. The original full-page desktop image independently shows
the same broken wrapping before any inspection-only hiding.

Both paired trials retain native Tab from the history button to the Gallery
link. A separate untrimmed actual-page request `r6-navigation` presses Tab and
Enter, opens Gallery and focuses its section at both widths. All three requests
report no script errors, unlabelled controls or horizontal page overflow.
Earlier unmodified whole-house and expanded Workshop trials likewise opened
without errors or overflow; no additional room repair was inferred.

Five existing checks pass:
`python3 -m unittest tests.test_recent_growth tests.test_public_site_polish`.
`git diff --check` passes. No new implementation-mirroring test was added.
Disposable fixtures, measurements and screenshots remain outside tracked files.

Stylesheet SHA256:
`304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`.
This is a native offline replay of witnessed public bytes, with a candidate CSS
overlay. It neither establishes live-network acceptance nor closes the R6
checkbox. Independent review should preserve newer styles and integrate this
scoped selector. Worth: visitors can read the complete Gallery action in one
place, including when the snapshot has not loaded older changes.
