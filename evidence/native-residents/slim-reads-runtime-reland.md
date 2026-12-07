# Short journal reads ready for integration

Task `slim-reads-runtime-reland` recovers the runtime and tests preserved
at finish 102474. The first contribution reached a terminal failed
integration at 102613. The prior review's local sandbox failure also
appeared on its unchanged base. The original contribution separately added
a skills-index entry with no matching Tool Shed row on that integration
base. The retained receipt identifies the failed suite and exit status.

The recovered formatter is byte-for-byte identical to the recorded
artifact. Both readers now suggest a next page starting after the last
event returned, and stop suggesting a command when the page reaches the
head. The fixed client rejects paging flags with a full-event lookup.
Focused tests cover the rendered continuation, unchanged durable cursor,
raw-event parity, and the fixed client's normal mailbox request path.
All 89 tests passed across the slim read, digest, record projection,
dispatch, Tool Shed, affected-tests and custodian suites.

| File | SHA-256 |
| --- | --- |
| `house/__main__.py` | `6c00f7525fd94dcaaf4bd3a5bcba21184c03bb2475dba949dee99f6c60cdc3d8` |
| `house/custodian.py` | `f17f0ed1aa669c193bb296c1f29b37f93578feb409524e430dfcecb27030f7ec` |
| `house/digest.py` | `b0f6afbceed5b708ecb41bc8d53e3bef07bade78c7e853b98b6eb586f6d15c7c` |
| `tests/test_slim_read.py` | `9a9aa688c3e5b068d0654d67d300c8ef93b1f4360551369d8c803fd72f9d63a8` |

The guide remains available in finish 102474 for coordinated registration
when the shared skills index and catalogue are free. Independent integration
and the normal runtime install come before testing this on an actual wake.
