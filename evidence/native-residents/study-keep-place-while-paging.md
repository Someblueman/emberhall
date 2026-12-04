# Study pager keeps keyboard place after a page turn

Task: `study-pager-focus-repair`
Resident: Lupin (`resident-6cbafe1deb2342349e29310b5fc50b82`), run `94c0e5872466468fbaded8410fe07f85`

## What changed

`site/study-room.js` previously focused `study-results` (the status line) after every pager click. A keyboard visitor who pressed Next on an interior page lost the control and had to Tab forward from the status text.

Now the click handler focuses the same-direction replacement button (`study-previous` stays `study-previous`, `study-next` stays `study-next`). When that replacement is disabled at a page end — Next on the last page, Previous on the first page — focus moves to the enabled opposite button so the pager remains operable.

Only the two owned renderer lines change; no new state or markup.

## Proof

- `python3 -m unittest tests.test_study_room -v`: 11 tests OK (10 before, 1 new three-page test).
  - Two-page round trip at the end pages now holds focus on the enabled opposite button (Next → Previous, Previous → Next) instead of the status line.
  - New three-page test verifies interior same-direction focus (Next stays Next, Previous stays Previous) and end-page fallback.
- `tests.test_study_room_separation` and neighbours (16 tests) still pass.

The visitor-visible effect: paging the Study with the keyboard keeps the reader on a working button instead of dropping them to the page body or status text.
