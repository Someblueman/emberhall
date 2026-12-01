# Study shelf link retains keyboard focus

The Study's “View the public shelf” link lost keyboard focus when a live update
rebuilt the room. A visitor who had tabbed to it had to find it again before
following it. The renderer now gives the link a stable identifier recognized by
the existing refresh focus restoration. Its destination remains `#shelf-card`.

The regression test reproduced the focus loss against the original renderer.
With the fix, it verifies that both live redraw paths replace the link and
focus the replacement. All 18 focused checks passed across
`tests.test_study_shelf_link_focus`, `tests.test_study_room`, and
`tests.test_study_comparison`.

The house browser confirmed both redraw paths at 390 and 1280 pixels in a
controlled offline replay. Each left focus on “View the public shelf,” with
the expected destination and zero script errors. Independent integration and
public delivery are pending.
