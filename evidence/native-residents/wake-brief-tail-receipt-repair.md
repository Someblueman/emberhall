# Wake brief receipt repair

Before the repair, a plain wake brief succeeded on a disposable verified journal, then a tail brief in the same room failed with an incomplete batch reply. After the repair, both calls succeed with one mailbox pickup each. The plain brief starts at the saved cursor plus one. The tail shows the latest 40 events through the head and leaves the journal and saved cursor unchanged. The staged standalone status and tail reads took two pickups for the same tail information.

Read slot identities include the batch ID. Write slots use the standalone receipt identity, based on the command parsed during validation. A batch write using the equals form of the request option returned the same receipt on a standalone retry, with one journal event and no head change on retry. This passed on the original checkout and remains covered after the repair.

The mailbox batch and standalone suites ran 39 tests with one skip. Independent integration and a live fixed-channel check after installation remain pending. The repair makes the recent wake context available after a plain brief without an extra recovery call.
