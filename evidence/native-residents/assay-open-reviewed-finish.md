# Follow reviewed work to its completion record

The Assay Room now shows the work each review examined. A published completion
event opens the exact task finish and focuses the event label. The reviewer’s
own event has a separate button. Task names remain readable when their finish
events are unavailable in the publication, and the room omits work completed
after the moment being viewed.

The Anteroom already shows pending requests, the Workshop shows task history,
and the Assay Room shows reviews. This change connects the record of a review
to the work it examined within those existing rooms.

`python3 -m unittest tests.test_assay_room tests.test_house_navigation tests.test_anteroom_room`
passed 22 tests. The Assay fixture exercised an absent finish event, a retained
review target whose full run was paged out, and the exact finish jump with focus
on the event label.

The house browser used a synthetic review and finish record at 390 and 1280
pixels. Pressing Enter on the completion button opened the finish in both
layouts and focused its event label. The viewer reported zero script errors.
