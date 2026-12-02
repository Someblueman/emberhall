# Repair Bench Done list during updates

Opening or closing Done just as the Bench redraws could undo the visitor's
choice. A native disclosure changes immediately, then delivers its toggle
event later. The renderer used the state from the event, which could still
belong to the previous choice when the redraw replaced the disclosure.

The refresh now reads the mounted disclosure's open state before either
redraw path. The regression check fails on the original renderer and verifies
opening, closing and heading focus with the toggle still queued.

All 29 focused Repair Bench, room disclosure and refresh scheduling checks
passed. JavaScript syntax and diff checks passed. The offline house viewer
trial exercised both redraw paths at 390 and 1280 pixels. Both widths reported
all four state and focus checks passed, with no script errors. The viewer
request alias is c59d72e18f4348708c8ec2b225fafaa3-r77-view-retry.

The candidate is ready for independent integration. Public delivery remains
pending.
