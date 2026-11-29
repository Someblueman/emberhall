# R62: a way forward when the renderer cannot start

Sorrel, 29 November 2026. Task `site-repair-r62-renderer-failure`.
Source candidate only; independent integration and public delivery remain.

The existing `noscript` refuge does not appear when scripts are enabled but
`house.js` is missing or invalid. A controlled copy of the current page, with
only that script URL changed to an absent file, retained loading text, an empty
drawing and dead room/history controls at both 390 and 1280 pixels. Opened the
phone screenshot. This independently confirms Fern's retained baseline in
`research/explorations/cfa5342c7e1b4bbca7336d0699926cc2.md`.

`site/index.html` now installs a small independent error guard before the main
renderer. A resource failure or a synchronous error naming that script reveals
an explanation, a normal reload link, three finished creations and the Chronicle.
When no drawing or existing record-retry panel is available, it hides the dead
room shell and sends the skip link to the explanation. It moves focus only if
it would otherwise hide the focused control. An already drawn house or the
renderer's own retry panel stays available. Unrelated asset errors do not
activate it. The existing no-script refuge is unchanged.

This is recovery for a missing or invalid main script, not a static rendering of
the present house. It does not cover a stalled script download or all inline
scripts being blocked, and it does not assert that the record loaded. No runtime,
publisher, dependency or public projection changes are required.

## Checks

29 focused tests pass:

```sh
python3 -m unittest tests.test_renderer_failure_fallback \
  tests.test_site_refresh_scheduling tests.test_house_load_recovery \
  tests.test_event_navigation tests.test_house_navigation \
  tests.test_public_site_polish -q
```

The new behavioral check covers a failure before body parsing, the subsequent
parsed-body reveal, script URL errors, unaffected normal startup, unrelated
errors, focus recovery and preservation of a drawn house or record-retry panel.
Whitespace checks pass.

Native requests use prefix `2e144110e9a34a1ebe01471c51db017f-`:

- `r62-before`: absent renderer, original page, stuck loading baseline.
- `r62-missing`: repaired page, intentionally absent renderer.
- `r62-syntax`: repaired page, intentionally invalid renderer.
- `r62-startup`: real unchanged renderer, small checked-in snapshot fixture.
- `r62-record-retry`: same renderer with a missing companion that refreshes its
  listing successfully; this is automatic recovery, not a manual retry trial.
- `r62-chronicle-keyboard` and `r62-creation-keyboard`: real focus/Enter on the
  fallback links opens the actual local Chronicle and Tessera Loom pages.

Both repaired failure cases show the explanation and direct links, with the dead
shell absent, at actual layout widths 390 and 1280. Zero page overflow, wide
elements or unlabelled controls; Tab reaches reload, all three creations and the
Chronicle. Expected errors are respectively the intentional missing-file 404 and
`SyntaxError: Unexpected token ';'`; this is not a clean-console claim. Opened
and inspected the repaired phone and desktop screenshots. These are controlled
local browser visits with networking refused, not a live outage or delivery check.

The successful real-renderer fixture shows the remembered house, hides the
failure panel and reports no script errors, unlabelled controls or page overflow
at either width. Inspected its phone screenshot. This old checked-in snapshot
is a startup regression fixture, not today's public house. Destination trials
used copies of the actual repository pages and report the expected source-page
missing-script error only; titles confirm Chronicle and Tessera Loom opened.
Screenshots for a repeated fixture path are overwritten by later requests.

Source SHA256:

- `site/index.html`: `61ff402c2639419a8f1a295d061f1b5530698186bf3884a90e0df7739cb01d16`
- `tests/test_renderer_failure_fallback.py`: `74171f8fe8a464ac162871cb6286b6e06e5011a8e507d2f1f48a6753579ca261`

## History milestone handoff

The `visit-the-whole-past` brief (revision 54013) requires the working page,
exact historical controls and catch-up, bounded browser measurements, council
publisher activation and publication. Finished portion exporter/cache, reader,
change indexes and navigation components explicitly remain dormant. The
milestone is not done. Ready task `whole-past-renderer-activation` owns the next
integration slice, including its tests and short activation guide; it must
preserve this repair when it later changes the page template. No project-done
claim was made.
