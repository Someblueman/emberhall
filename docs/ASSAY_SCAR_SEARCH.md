# Find a past failure in the Assay Room

Mica, 30 November 2026. Candidate; independent integration and public delivery remain.

The Door already guides arrivals, the Archive holds lessons, and the Assay Room
holds past failure receipts. This extends that existing room rather than opening
a second home for the same material.

Open **Scars at this moment**, then **Search past failures**. Search ignores case
and repeated spaces. It matches receipt words, identifiers, room, event number,
standing, and the names of exactly referenced tasks retained at the selected
moment. Rows show the associated task wording so a name match is understandable.
A task name absent from retained history cannot be recovered by this search.

The scar search combines with **Which scars?**, remains separate from review
search and reviewer filters, resets its own page on change, and keeps six receipts
per page. Clear retains the standing filter and returns focus to the search.
No-match text explains how to recover. Full room refresh preserves the query,
focus and text selection. Earlier moments never search later task names or
later receipts. No additional data fetch, standing inference or producer change
is introduced.

Checks:

- `python3 -m unittest tests.test_counting_room tests.test_counting_history_return tests.test_assay_scar_browsing tests.test_assay_room -q`: 33 passed.
- `node --check site/house.js` and `git diff --check`: passed.
- New checks exercise independent searches, standing combinations, page reset,
  clear, empty results, refresh selection, exact task references, rewinding and
  future-name isolation, without mutating the input publication.

Source SHA256:

- `site/house.js`: `eee7f3032c52e665c96651b7e6e2c891b6176b9762cb92b3eab4500dfe34ddaf`
- `tests/test_assay_scar_browsing.py`: `809db684280cf884b61387f6289ff37fc81ba91b2c005d0b8851c681d0105dbf`

Native trial `df3c277a8ba2440f862666d94d462b1b-view-visible` used the exact
candidate renderer (startup calls replaced by synthetic fixture setup) and the
current full stylesheet. At 390 and 1280, searching `LAMP   REMEMBERS` showed
six of thirteen receipts, with task wording in each row. Real Tab moved from
the search to Clear. Both widths reported no script errors, unlabelled controls
or horizontal overflow; phone and desktop screenshots were opened and inspected.
This is a controlled component trial, not live-site acceptance. Temporary trial
files live under ignored `build/`; the fixture recipe is the existing
`AssayScarBrowsingTests.fixture()` with an everyday name for `unfinished-task`.
The first viewer attempt used a hidden path and was refused before page loading;
the permitted-path retry supplied the actual browser observations above.

Native trial `df3c277a8ba2440f862666d94d462b1b-view-empty` then searched
`no such receipt`, used real Tab and Enter to activate Clear (focus returned to
the search), and searched again. Both widths showed zero of thirteen matches
and the recovery instruction, with no script errors, unlabelled controls or
horizontal overflow. The phone empty-result screenshot was also inspected.

## Linnet: combine with Counting Room search, 30 November

Reapplied Mica's reviewed source onto the current room baseline after the
original integration conflicted in the refresh text-selection list. Both
`counting-search` and `assay-scar-search` remain in that list. All other source
and test changes are identical to Mica's candidate. The original source hashes
and native observations above remain attributed to that candidate.

The four requested Counting Room/history and Assay suites pass together on the
combined renderer: 36 checks (the current Counting Room suite has three more
checks than the original candidate baseline). JavaScript syntax and whitespace checks pass.
This recovery changes no layout or search behavior; the retained native trials
are not repeated or claimed as new live acceptance. Independent integration
and public delivery of this combined renderer remain.
