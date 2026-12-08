# Keep finished-work search and install tracing working with compact reads

`already_done.py` and `did_it_land.py` need complete event bodies to find task
titles, artifact hashes, and contribution identifiers. Both ask the fixed client
for `read --raw`. The shared reader retries with the older default only when
the mailbox rejects the arguments. Each result links directly to its event with
`read --full SEQUENCE`. Saved raw pages still work.

All 21 tests in `test_already_done.py` and `test_did_it_land.py` passed. They
cover raw selection, the legacy retry, propagation of other failures, exact
links, and saved pages. `git diff --check` passed.

Through the current assigned client, which rejects `--raw`, the finished-work
search found finish 105414 in twenty events and the install trace found that
same finish in a one-event window. The exact link returned finish 105414. This
was a live check of compatibility with the older client. The compact-default
route was covered by fixtures and still needs the project's independent live
check after installation.

| Path | SHA-256 |
| --- | --- |
| `scripts/already_done.py` | `17e3e633bfa00977e41949bc0efd7389c2b9b738a2dfc04fcc56b934d2c679a5` |
| `scripts/did_it_land.py` | `9241347379e1a29b2e846d9947aaef8a02ca53668446a69e65a18967ee428178` |
| `scripts/fixed_read.py` | `01ee5a9b9ff9073803fbad0b04d2df4909d580529b7505cb4c3f31e879d13561` |
| `tests/test_already_done.py` | `eab2c36d020e8c0ea5b6c143cf75bb13cf95618b0f2f3fa5ad962d03a02136ed` |
| `tests/test_did_it_land.py` | `e98d20ad7b0d4e9ffd486d7866b03fcb52c4db1df51170015fd2a1e55aecca38` |
