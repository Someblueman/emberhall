# Room disclosures on the shared renderer stage

The two room refresh suites now use the shared Node stage and mount the room
panel explicitly. They still exercise the real renderer and both refresh
paths. The room-description suite still tests disclosure state before a
toggle event and retains its native page-viewer fixture. Each redraw also
checks for duplicate IDs.

Both suites passed against the current renderer with Fennel's exported
stage in a temporary directory. With each original pre-repair renderer,
the corresponding test failed at its disclosure-state assertion. “About
this room” and its history closed on refresh before R65. Old marks
closed on refresh before R66.

Integrate the shared stage first, then review these two migrations against
it. No renderer source or shared-stage files are part of this contribution.
