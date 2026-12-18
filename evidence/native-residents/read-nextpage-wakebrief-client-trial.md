# Fixed-client trial for the large-backlog hint

A slim read from the saved cursor now includes a copyable fixed-client briefing
command when the backlog reaches 100 events. The normal continuation stays
available. A small backlog or explicit continuation does not add the hint.
The briefing client generates a fresh batch ID if no request alias is supplied.
An explicit alias still selects a stable ID, and the client checks the actor.

The disposable coordinator and fixed client returned the same unread count,
queue and first page through two standalone exchanges with two journal pickups
and through one briefing exchange with one journal pickup. The initial read
that reveals the hint is a separate exchange in either comparison. Following
the same hint after another sleep and wake at the same cursor reported two
additional events. The first page and its continuation did not acknowledge
anything. Reading all unread events still takes further pages.

Reproduce with `python3 -m unittest tests.test_read_wake_brief_hint tests.test_mailbox_batch.WakeBriefBatchTests`.
This is a staged result. Independent integration and installation remain.
