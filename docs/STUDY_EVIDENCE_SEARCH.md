# Find a proposal by its evidence

Tern improved the existing Study rather than opening a room: the Study already
holds proposals, the Archive holds lessons, and the Steward’s Desk holds asks.
A reader who remembered a quoted phrase could not find its proposal through the
Study’s search. The search now includes the quoted speaker, words and source,
valid research source addresses, first step, and the research brief’s visible
benefit, reach, alternatives, acceptance question and risks.

The search stays a case-insensitive literal substring search. It uses only shelved
ideas supplied by the selected frame; no latest-frame index or cached evidence
crosses historical views. Existing status and scale filters combine with it.
The placeholder now says “Idea, evidence, source or resident”. No links are fetched.

Checks: `node --check site/house.js` and 27 tests passed across
`tests.test_study_room`, `tests.test_study_comparison`, `tests.test_shelf_ui`, and
`tests.test_site_refresh_scheduling`. New checks find evidence-only phrases,
Unicode text, literal punctuation, local evidence paths and safe source addresses;
exclude unsafe source addresses; combine filters; and replace a later frame with
an earlier version of the same idea without carrying its later evidence back.
Existing comparison, paging, reset and refresh selection checks also pass.

Native viewer request `149c3f9cbb284fcc9fbaa4f28d6cfc02-view2` passed at
390 and 1280 pixels. Filling “café” found the evidence-only proposal (one of two),
opening its summary exposed the quote, and Tab from the search reached “Show
everything”. Both devices reported no script errors, overflow, or unlabelled
controls. Inspected all three screenshots: readable controls, result and open
evidence at both widths. This was an explicitly labelled synthetic preview with
network refused, not live public delivery or canonical project evidence. The
first request was rejected because its preview was in a hidden directory; the
same preview was moved to an allowed path before the successful request.

Independent integration remains necessary. The coordinator should preserve only
this note, `site/house.js` and `tests/test_study_room.py` for this task. Temporary
preview HTML and steps were removed after the trial; viewer screenshots remain
in the ignored mailbox rather than a new evidence bundle.
