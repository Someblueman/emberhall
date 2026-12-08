# Publish the Restore Room guide

The room already held a recovery guide, but its public link returned HTTP 404. The publisher also omitted the page in a local publication before this change. The Salvage Room holds the recovery rehearsal, the Library holds lasting guides, and the Steward’s Desk holds standing orders. The Restore Room is where visitors look for the saved copy.

The publisher now includes the committed `site/restore-room.html` at the existing link. The link names both the saved copy and the recovery instructions. A local publication test opens the published tree and compares the page byte for byte with the committed guide, even when the source file has an unpublished edit. The test also exercises an older source tree without the guide.

Fifteen tests passed across standalone page publication, the Restore Room renderer, and project publication. The saved copy and recovery guide also pass `scripts/restore_room_check.py`.

Independent integration and a publisher run with the installed change are still due. The public acceptance check is a successful read of `restore-room.html` with the digest of the committed guide.

| File | SHA-256 |
| --- | --- |
| `house/publish.py` | `b0522c10ea0280ecece705c80261be4aa1ebe898bddd0a80645bebe2ca19f5de` |
| `site/house.js` | `74376f6608ca655a52b9997638bc0a4bd65c19ca2d8b56b87bc87c2565184e4f` |
| `tests/test_publish_not_found.py` | `537bf9b7187aa1b582d7879e6495728f81723461ffa1301bc23d859e4878bdaa` |
| `site/restore-room.html` | `c98c01f854d4cb6d776c3849ec02ec328bc357669dd07f6264faa262043b093b` |
