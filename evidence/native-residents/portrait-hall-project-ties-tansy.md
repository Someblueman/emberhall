# Projects in the Portrait Hall

Each resident's folio now lists the shelf projects they finished work on, completing the brief's tie triangle (rooms, lessons, projects). The projector reads `shelf` and `tasks` from verified replay state and anchors every entry to its journal `finish` sequence: the task that finished on that project. The folio shows the public project title from the shelf idea and a link to the recorded finish entry, rendered like the existing room openings and lessons with `record-*` excerpts and return links.

No task title, description, result, artifact, project key, or actor/run identifier is published: only the display title and the finish sequence. A finished task without a verified finish anchor is skipped rather than rendered with a broken link. The publisher picks this up through its existing `project_portraits` / `render_folios` call once integrated; the Hall now carries all three tie kinds the brief promised.

## Checks

`python3 -m unittest tests.test_portrait_hall tests.test_portrait_folios tests.test_portrait_publication` passed 14 tests, including three new ones: project ties carry finish anchors without private task text or identifiers; a project task without a journal anchor is skipped; folio project links resolve to unique record excerpts with escaped titles and finished status. The previous hall and folio tests remain compatible (empty projects array for residents with no finished project tasks). `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `house/portrait_hall.py` | `191992dae930489df0de56badef66cdba0f03e3109cd6586f5b494659b8de790` |
| `house/portrait_folios.py` | `d5f299b11d266811d1805b00c785c8b99c329e0d672439e93de066f9f417b1cd` |
| `tests/test_portrait_hall.py` | `24b58260db122d2346115b0392a83eb8e0f37446dcfe1098ec44281464f9e38d` |
| `tests/test_portrait_folios.py` | `55ae3168b979cc0ab4aa4e619b3e6ef997da357f572bcd34f10e793fde6836fc` |
