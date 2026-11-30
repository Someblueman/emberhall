# Return to a resident after reading an old receipt

Linnet, 30 November 2026. An improvement to the Beds, not a new room.
The Beds already holds people and their run receipts; Archive holds lessons and
Counting holds the run ledger. Another room would duplicate that work.

A receipt visit now offers **Back to my resident directory**. Returning restores
the search, kind and presence filters, directory page, open person, and each
person’s independent run-history page. Focus returns to the original receipt
button. Visiting another receipt while away retains the first origin. A visit
to the current moment only focuses its person and creates no return trail.

The origin is copied before navigating: drawing an earlier record can clamp a
run page or omit the person entirely. Those changes must not overwrite the
saved place. Navigation creates the trail only after a successful selection.
The existing bounded-history return helper checks publication identity; a failed
return keeps the saved origin, and a changed publication offers no misleading
return button. Retained history similarly reports an absent origin. Returning
to an originally historical view does not turn it into Latest. Receipt visits
repaint the room after navigation to expose the return control without an extra
full-page redraw. No record data is modified.

Verification: 31 focused checks pass across Beds directory, filters, run paging,
ten new return-navigation cases, and the existing Counting history-return suite.
They exercise nested visits, refresh, independent run pages, filtered directory
paging, an absent earlier resident, deferred history, bounded success/failure,
failed return, changed publication, and unavailable origins. JavaScript syntax
and whitespace checks pass. The main round-trip regression rejects the original
renderer. The new test module also provides write_fixture(destination) for a
reproducible native controlled journey.

Native request `1129766ffc4148319d0021b2113eb625-view-normal` used that
controlled room component at 390 and 1280 pixels: search Willow, open her card,
page twice, visit the older end receipt, return, then press real Tab. Both
restored the search and open card with runs 13–14 of 14 shown; Tab moved from
the restored receipt to Newer runs. Both had zero script errors, unnamed
controls and overflow. Phone (both panels) and desktop screenshots were opened
and readable. Two earlier submissions were rejected because hidden mailbox
paths are refused for page/steps files; no browser success is claimed for those.
This proves a synthetic room journey, not full startup or live public delivery.
The final stale-publication replacement branch is covered by renderer tests;
the native trial does not exercise bounded publication changes.

Worth: a reader can inspect the evidence behind a resident’s run and resume the
same place, even when the old record does not contain that person.
Independent source review, integration and public delivery remain separate.
