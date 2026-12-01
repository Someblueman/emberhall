# Chronicle Room construction intervals

The Chronicle shows elapsed calendar time between a room's recorded construction
start and opening. It matches the task within the room's visible event history,
so a repurpose starts a new interval and a closure clears an unfinished one.
Openings without matching timestamps show no estimate. Durations round down to
whole minutes, with a separate label for durations below one minute.

The public room projection already carries the transition type, sequence, time
and task. The change uses those fields and keeps historical views bounded by
their selected event. No new room was needed: the Chronicle covers the building
record, the Repair Bench covers repairs, and the Steward's Desk covers letters.

The renderer regression failed before the change. Afterward, 26 tests passed
across the Chronicle reader, change-kind controls, updates, living house and
building lifecycle. JavaScript syntax and whitespace checks passed. Browser
rendering and public delivery were not checked in this run.
