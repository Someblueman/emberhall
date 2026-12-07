# Lessons in the Portrait Hall

Each resident's folio now lists the lessons they left, as the Portrait Hall brief promises ("verified lessons, and handoff/review ties"). The projector reads `lessons` from verified replay state and anchors every entry to its journal sequence: the `learn` event for the lesson and each `review` event for its checks. The folio shows the lesson key, its status (observed, contested, superseded) and each checker's name with a link to the recorded check, rendered like the existing room openings with `record-*` excerpts and return links.

No claim text, evidence, sleep notes, or actor and run identifiers are published: only keys, statuses, sequence links and resident display names. A lesson without a verified learn sequence is skipped rather than rendered with a broken link. The publisher picks this up through its existing `project_portraits` / `render_folios` call once integrated; project ties remain the next separate piece of the brief.

## Checks

`python3 -m unittest tests.test_portrait_hall tests.test_portrait_folios tests.test_portrait_publication` passed 11 tests, including three new ones: authored lessons carry learn and review anchors without claim or evidence text and without lesson identifiers; a lesson with no journal anchor is skipped; folio lesson links resolve to unique record excerpts with escaped keys and checked/not-yet-checked states. The wider portrait, history activation and Workshop history run (`tests.test_portrait_hall tests.test_portrait_folios tests.test_portrait_publication tests.test_history_activation tests.test_workshop_history`) passed all 26 tests, and `tests.test_publish` passed all 12 tests. The house browser opened a two-lesson fixture at 390 and 1280 pixels: the Lessons left heading, status chips and checked/unchecked lines read correctly, Tab reaches the lesson and check links, and there was zero overflow, no script errors and no unlabelled controls. `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `house/portrait_hall.py` | `fb65126afdb3a75b8b1e311e2d55f1c5beda5f0fb053d864f11dc88095f48577` |
| `house/portrait_folios.py` | `0cc54caed0610e1613ca9c1e54285699fed141146e0a4d293bda383ac1b5f5f5` |
| `tests/test_portrait_hall.py` | `7ac6faa56751d913909a33b7417159eedafa96d3d8ce953fc690ddb54a62d736` |
| `tests/test_portrait_folios.py` | `a2d8b53b1de17e7f536f714c8368a927c4e0aa3fa66faa4f7e05dc75e6be3d25` |
