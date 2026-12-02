# Find an Assay Room review by event number

A visitor who has an event number can enter it in the review search. The full
button label also works, with case and spacing normalised. Matching uses the
review's sequence in the selected moment and still respects the reviewer and
outcome filters. A bare number without a review at that moment falls through to
the existing text search. The source history keeps its existing text matching.

The renderer fixture shows that both `Event 3` and `3` find exactly one
review among 19, that the reviewer-family filter can hide it, and that a
moment before the review shows no match. It also checks that a bare number
still finds source titles containing that number.

`node --check site/house.js`, `git diff --check` and all 11 tests in
`tests.test_assay_room` and `tests.test_assay_scar_browsing` passed. The
fixture exercises the candidate renderer locally. Public delivery awaits
independent integration.
