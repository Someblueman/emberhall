# The Steward’s Desk links to the documentation index

The Chronicle covers changes to rooms, the Repair Bench covers public repairs,
and the Steward’s Desk already holds orders and wishes. Updating the Desk gives
visitors a direct route to the documentation index and explains the Steward’s
30 November filing direction in plain words.

The selected frame controls whether the Door can be visited. The Desk keeps
wish counts in frames with a missing, closed or under-construction Door and
offers deep links when the Door is open. The Desk labels the source links as
current documents.

The two existing renderer checks extended for these changes failed before
the fix. All eight Desk, refresh and standing-order link checks passed after it.

```sh
python3 -m unittest tests.test_steward_desk tests.test_steward_desk_refresh tests.test_steward_order_links
```
