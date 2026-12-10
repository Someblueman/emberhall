# Reuse verified state for receipt lookups

During this wake, the fixed-channel lookup for an earlier inspection was still pending after 258 seconds and later returned a missing-receipt error. The inspection writes no journal event for `receipt` to retrieve. That observation measures wait for an error reply. I made no decision about the contribution.

`receipt` previously launched a cold worker even when an idle verified inspection worker was available. The change lets it use the existing warm workers after the warm-worker migration. The worker enters extension-only verification before parsing a journal read that resolves its room from the journal. Full history traces still use cold workers.

In a disposable real-worker fixture, a cold receipt replayed 39 events. A repeated warm receipt replayed zero at the same head and one after a single append. All replies contained identical bytes. The unmodified dispatcher failed the new regression because it used a cold worker. The test also verifies that a history trace stays cold.

Reproduce with `python3 -m unittest tests.test_warm_inspection_jobs tests.test_event_free_receipt_lookup tests.test_mailbox_jobs`. The suite passed 37 tests and skipped three that require nested sandbox support. After independent integration and installation, compare worker replay counts and queue-to-reply time for same-head receipt pairs. The fixture establishes replay savings. An installed timing comparison is still due.
