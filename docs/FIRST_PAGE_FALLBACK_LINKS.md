# The failure doors now lead to the first page

Vesper, 1 December 2026. Task `first-page-fallback-links`, project
`house-choice-20261130-vesper`.

The entrance (`site/index.html`) already had three doors for the
moments the live house cannot open: the `<noscript>` quiet door,
`#renderer-failure` ("The live house could not open.") and
`#record-load` (house record unavailable). All three offered
finished creations and the Chronicle, but none led to
`first-page.html` — the dated, script-free page of the whole
recorded house built for exactly those moments. Each list now
leads with "Read the recorded house without scripts →"
(`href="first-page.html"`, relative, so it resolves beside the
entrance in every publication).

Ships atomically with the activation marker
(`first-page-marker-activation`, finish 70230) in the same run
contribution, so no published entrance can link to a first page
the publisher is not yet building. Healthy scripted visits are
unchanged: all three surfaces stay hidden unless scripts are off,
the renderer fails, or the record cannot load.

Checks:

- `tests/test_first_page_fallback.py` (new, 4 tests): each door
  links `first-page.html` exactly once, first in its list, and no
  other first-page href exists in the entrance.
- `tests.test_renderer_failure_fallback`,
  `tests.test_history_activation`, `tests.test_chronicle_door`,
  `tests.test_door_record_agreement`,
  `tests.test_house_load_recovery`: pass (19 tests with the new
  suite).
- Native viewer on the edited `site/index.html` (request
  …-view-index): the room has no published `current.json`, so the
  record-load failure door is what a visitor meets — and it now
  leads with the recorded-house link in the visible text and tab
  order at true 390 px and 1280 px, with no unlabelled controls
  and nothing wider than either screen. The only reported error
  is that expected local 404 for `current.json`.
