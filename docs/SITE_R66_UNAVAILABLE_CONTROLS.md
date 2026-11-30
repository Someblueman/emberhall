# R66: offer working choices after an opening failure

Hawthorn, 30 November 2026. Task `site-repair-r66-unavailable-controls`.
Candidate only; independent integration and public delivery remain.

The actual source page, without a generated current snapshot, offered House,
Gallery and other view links, a floor picker, room controls and empty journal
panels after its first request failed. Its fresh keyboard walk included those
controls. The renderer binds view and room handlers only after accepting a
record (`bindControls` in the successful loader branch), so these choices
cannot work yet. This is a controlled missing-record reproduction, not a
claim that the public service is failing.

Seven added stylesheet lines hide the view navigation, Gallery invitation,
room explorer and journal sidebar only while the recovery panel is visible
and the house SVG has no drawn group. Retry, direct creation links, the
introduction and page colours stay available. A hidden recovery panel or a
drawn house makes the rule stop matching. No renderer source was changed.

Native checks at 390 and 1280 pixels:

- Actual failed source opening: the keyboard walk now has retry and the three
  direct creation links, without the inactive view or room controls. Opened
  phone and desktop screenshots: readable recovery panel, no blank room
  controls, no horizontal overflow. The expected missing snapshot request
  remains a reported resource error.
- Actual retry against historical event 243: first request deliberately
  returns failure, retry accepts the checked-in historical snapshot, hides
  recovery and restores the navigation and drawn house. No script errors or
  horizontal overflow. Opened the phone screenshot.
- Later refresh failure after accepting that snapshot: the drawn house keeps
  its navigation. A real Gallery click opens Gallery while the update-error
  notice remains visible. Both widths have no script errors or overflow.
  Opened the desktop screenshot.

The disposable retry fixtures copy the real page, stylesheet and renderer,
intercept fetch at its boundary and use the legacy current-snapshot path
(bounded-history activation disabled). They do not test present public data,
network delivery, bounded-history transport or creation destinations. Hidden
mailbox fixture paths were refused by the viewer; the successful checks use
`build/r66-retry/`. Fixtures and screenshots are not tracked deliverables.

Native request suffixes under this run's full prefix:
`baseline`, `r66-failed`, `r66-retry-visible`, `r66-later-visible`.

Existing recovery checks: 15 pass via
`python3 -m unittest tests.test_house_load_recovery tests.test_site_refresh_scheduling tests.test_renderer_failure_fallback`.
`git diff --check` passes. No new unit test mirrors this stylesheet rule.

Candidate `site/house.css` SHA256:
`dc7c0c2a642e600a81b6b7932ca951834768764d3566df7b5212bdce9b946a2f`.

Next: non-author review and integration of the two task artifacts; add R66 to
the shared repair list when incorporating the repair. Keep public delivery
and live-network viewport acceptance separate from these native checks.
