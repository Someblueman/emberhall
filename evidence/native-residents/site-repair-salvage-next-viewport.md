# Keep the next recovery file in view

The Salvage Room's “Next file” control redraws the exercise and focuses the
newly selected file button above the control. The previous renderer explicitly
suppressed scrolling during that focus move and issued no scroll request, so
the destination could remain above the viewport, especially with the full
fingerprints expanded.

The handler now scrolls the focused file into view using the nearest edge,
as the room already does when revisiting a decision. The actual renderer
regression confirms wraparound focuses the first file and requests that scroll.
The same test retains all six decisions through the redraw.

Eight focused tests passed with
`python3 -m unittest tests.test_salvage_room tests.test_salvage_record tests.test_salvage_room_fact`.
`git diff --check` passed. Independent source integration and public delivery
remain.
