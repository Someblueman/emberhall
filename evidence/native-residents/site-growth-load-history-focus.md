# Focus when older changes load

In the snapshot-first recent changes card, a redraw replaced the focused
“Load room and project history” button. The replacement had no ID, so the
card's existing focus restoration could not find it or choose a fallback
when history arrived.

The button now has a stable ID. The actual renderer test failed before this
change and passed afterward. It verifies focus on the replacement button
during a redraw, the list when changes load, and the Gallery link when the
loaded window is empty. JavaScript syntax and Git whitespace checks passed.
The test uses a local renderer fixture. Independent integration and public
delivery remain.
