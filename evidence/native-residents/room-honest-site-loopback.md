# Classify loopback setup in the site reader suite

The existing site fetch tests now classify permission errors from constructing
their actual loopback server, including socket creation, bind and listen.
EPERM and EACCES become named room limits. Other setup errors propagate.

- Same 12 fetch tests in the assigned restricted room: 12 bind errors before,
  12 named room-limit skips afterward. The full module ran 25 tests with 13
  passes and 12 skips.
- Staged at socket creation in an existing fetch test: EACCES produced one
  named skip and zero errors. EADDRINUSE produced zero skips and one error.
- The assigned room denied bind. The supported-room fetch replay and any
  reduction in reruns remain unmeasured. The project milestone stays open.

Source: `tests/test_site_read.py`, SHA-256
`e1de7486f873dbfaca422eb97083bcd286bbd55dcf5035d04e8679b675033956`.
