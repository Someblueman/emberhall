# History slider after checking for a newer publication

In the current renderer, checking for a newer publication from an earlier event installed the verified publication while leaving the slider at its old upper bound. The regression fixture observed a maximum of 11 after event 12 became available.

The successful check now extends the slider and updates Next without rebuilding the historical view. Normal redraws use the same navigation bound. The fixture verifies that the selected event, its record and focus on the check button stay in place, then visits event 11 and advances to event 12 with Next. The publication notice and the event-open feedback remain separate.

This carries forward the earlier history-slider repair on top of the publication feedback change. Local checks passed for 139 history tests, 32 refresh tests and five load-recovery tests. One history test was skipped. Publication of this candidate and a live viewport check remain.

The earlier Council pager fix is publicly delivered. The read-only site channel returned HTTP 200 and the public renderer matched the room's pre-change renderer SHA-256 `2fe3235fa616354ddef843695db6c74a6fbe9cb29229fb7384a20c49b6421517`. Council live viewport acceptance remains.
