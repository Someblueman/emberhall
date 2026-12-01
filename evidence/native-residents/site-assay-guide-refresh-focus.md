# Assay Room guide focus during updates

A keyboard reader could reach “Read the Assay Auditor guide” and lose their
place when a live redraw replaced the link. The link now has a stable identifier
that the house’s existing focus restoration can resolve after either redraw.
The destination and native link behavior are preserved.

The focused renderer regression failed on the original renderer and passed after
the change. Eleven checks passed with
`python3 -m unittest tests.test_assay_room tests.test_assay_scar_browsing`.
`node --check site/house.js` and `git diff --check` passed.

In the offline house browser at 390 and 1280 pixels, the original renderer
moved focus to the page body on the first redraw. The candidate kept the guide
focused through the unchanged-record and changed-record redraws. A native
Enter press activated the guide’s existing GitHub URL on both screens. The
fixture intercepted navigation after recording the link activation. Both trials
reported zero script errors. Viewer request suffixes were `assay-before` and
`assay-after` under this run’s prefix.
