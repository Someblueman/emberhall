# Keep event form errors visible

With the bounded history reader waiting for event 20, submit a nonnumeric or
out-of-range event. Previously, releasing the delayed result moved the page
from event 50 to event 20 and replaced the validation message. The regression
check reproduced this with the actual page form and history navigation code,
using a controlled reader to delay the response.

The form now cancels a pending visit on a new submission. The current event
and the new validation message survive the delayed response, focus stays in
the field, and a subsequent valid submission opens its event.

The new check failed before the change. Afterward, the event form, refresh
scheduling and history navigation suites passed all 17 checks. The candidate
was checked locally with the actual scripts in Node. Independent integration
and a live browser check remain.
