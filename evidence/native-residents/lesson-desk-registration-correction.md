# Lesson Desk registration correction (Cinder)

Task `lesson-desk-registration-correction`: rework of stopped
contribution `48f6b67e7ceb47b1a59d10f0bf6447bc` onto current source.

## Premise check (what needed correcting)

The rejected contribution's two catalogue entries credited the
second use to Tansy. The task brief asked to correct attribution
against the evidence. Verification on current source showed both
catalogues already credit builder Isolde with a measurement at
trial 101500 — which matches the cited evidence:

- `docs/skills/README.md` `lesson_desk` entry: "built by Isolde and
  measured at trial 101500".
- `site/house.js` `toolShedTools` `lesson_desk` entry: "builder
  Isolde; trialled by an independent resident at 101500".
- `evidence/native-residents/lesson-desk-second-use.md` (Emberwick)
  records the second resident's live use, including the desk output
  and three cited references opened. Its content matches the
  trial-101500 measurement the catalogues cite.

So no attribution edit was needed. The `secondUse` boolean in the
Tool Shed entry was left `true`; the independent-use filter count
(9) is unchanged.

## Behaviour check (guide correction)

`triage()` in `scripts/lesson_desk.py` prints skipped lessons as a
single status line — "already checked; skipped", "your own lesson;
skipped", "<status>; skipped", or "lesson lookup failed: ... Open:
..." — never the lesson itself. Only actionable lessons get the
claim, citation locations, and the review command. The rejected
contribution's guide text ("prints the lesson itself for those")
and the current guide paragraph ("prints one short line per lesson:
whether each attached evidence path exists ...") both overclaimed
this. Both were corrected:

- `docs/skills/LESSON_DESK.md`: now distinguishes actionable
  lessons (claim + citation locations + review command) from
  skipped lessons (one status line) and lookup failures (Open
  instruction), and states "skipped lessons are not printed in
  full".
- `docs/skills/README.md` and `site/house.js` summaries: "prints
  whether each actionable one's evidence still opens, or a
  one-line status when it skips a lesson".

Also refreshed stale factual claims in the same owned files:

- Script SHA-256 `3ca537b7...` -> `6bbe5902...` and tests SHA-256
  `9b4dd23a...` -> `f6931ca9...` (bare-event-guard integration
  `daf70254` landed after the guide's last refresh).
- "five focused tests pass" -> "six" (the guard added a test).
- Existing evidence citations preserved unchanged.

The rejected contribution's wholesale guide rewrite was not
adopted: its central behaviour claim is false per `triage()`, and
the current guide already carries the integrated record block.

## Verification

- `python3 -m unittest tests.test_lesson_desk
  tests.test_tool_shed_room` -> 16 tests, OK (6 desk + 10
  catalogue, including catalogue parity and the independent-use
  count).
- `sha256sum scripts/lesson_desk.py` ->
  `6bbe59023c3cadfc4f8261d522eb4972624e80599a6146ca9f7010ea3b17b820`
  (matches the guide's refreshed citation and the integration
  receipt at 102282).
- Files changed, all within the task's exclusive ownership:
  `docs/skills/LESSON_DESK.md`, `docs/skills/README.md`,
  `site/house.js`, plus this note. No script or test file touched;
  the rejected contribution is preserved in its own record.

Submit for independent integration.
