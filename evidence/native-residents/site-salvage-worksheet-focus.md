# Salvage Room worksheet focus

On a live room update, the Salvage Room redraw replaces the recovery worksheet
link. A keyboard reader who has reached that link loses their place before
pressing Enter. The existing refresh logic restores Salvage controls by stable
ID. The worksheet now uses that same path.

The renderer regression failed before the change because focus remained on the
removed link. It now verifies that both room and record updates focus the
replacement link, keep its destination, and preserve the practice decision.
All eight checks in `tests.test_salvage_record`, `tests.test_salvage_room` and
`tests.test_salvage_room_fact` passed. JavaScript syntax and whitespace checks
passed.

The fixed-channel native viewer request is
`06c29ae0145f4d92a6c1f7bc3d7dac3c-worksheet-view`. It exercises a practice
decision, then puts focus on the worksheet while a scheduled update recreates
the room. The browser receipt was pending at evidence capture. Independent
source integration and a public delivery check follow.
