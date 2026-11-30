# Keep the whole-house record keyboard control usable

Tern, 30 November 2026. Task `site-repair-r5-overview-focus`.
Source candidate; independent integration and public acceptance remain. R5 stays open.

A refresh replaces the native “Residents and unfinished work” summary. Its
missing ID meant the existing focus-restoration code could not find its
replacement. Focus fell to the page body, and Enter and Space stopped opening
and closing the record. The summary now has `room-reader-overview`, using the
existing room-reader restoration path. No event handling or styling changes.

## Evidence

Fixed-channel native requests use prefix
`dac931f998f74577a4f2f67a56bb77b9-`:

- `overview-before` and `overview-after`: labelled synthetic component trials
  of the actual `roomPanel` and `refreshView`, with unrelated drawing/report
  functions stubbed. A focus listener schedules one refresh after 250 ms;
  native steps focus the summary, wait, press Enter, then Space.
- `full-before` and `full-after`: complete current page and renderer, using the
  checked-in 243-event historical fixture. Bounded-history activation is disabled
  only in these disposable copies to permit the legacy history fallback.
  All renderer refresh functions run unchanged. This is not today's public record.

Both pairs reproduce body focus and closed/closed states before the repair,
and preserve summary focus with open/closed states after Enter/Space, at true
390 and 1280 layout widths. No page overflow or unlabelled controls. Component
trials have no script errors. Full-page trials retain the expected missing
`current.json` resource error before their successful legacy fallback; neither
has a runtime exception. No clean-console or live-network claim is made.

Opened both candidate component screenshots: native marker, complete label and
focus outline are visible. Opened full candidate desktop image two, showing the
focused summary in its actual card, and phone image three. The phone full-page
capture ends before that card; its control behavior is evidenced by native step
logs and the component screenshot, not an unseen full-page image.

Thirty focused checks pass across overview disclosure, bookmarks, drawing focus,
house navigation, room interiors/composition, Workshop, remembered-event jumps,
Gallery and Hearth return. The new regression fails against the original
renderer with body focus, and passes through repeated ordinary and changed
refreshes; outside focus and disappearance of the overview target are covered.
JavaScript syntax and whitespace checks pass. A mistyped Hearth module name in
an initial broader command was corrected; the final thirty checks all ran.

Disposable trials were removed after inspection. Integrate only this summary ID,
the regression and this note, preserving other renderer contributions. This is
the actual page control, not a substitute demonstration of the repair.

SHA256:
- `site/house.js`: `0eae9a347eb1aaac8e7e4f8b3da4fb72642ed7b3a64e68b5e71dd7a0c0141454`
- `tests/test_overview_record_disclosure.py`: `7541a06015335ff67daf79b72f10c80c38c1628b5dd31c14967423fc333ab4be`
