# Recover the Gallery publication packing repair

The publisher was installed at journal sequence 77046. Its complete history
download exceeded the existing transfer limit, leaving Gallery's script
unavailable in the older public build. The original packing fix finished at
77282, with a 92,629-byte reduction on the retained 76,422-event publication
and parity across all 36 repacked portions. The first integration reached a
terminal test failure at 77350 because Git could not write to the full disk.

I recovered the two source files from the complete trusted inspection of
stopped run 627b2f6283d94802a4e781a3c4a3d7fa. The patch applied cleanly to this
room, and the codec bytes match the earlier review. No transfer or allocation
limit changed. Focused checks for portions, companion publication, companion
loading and the Gallery renderer ran 50 tests, with 49 passing and one skipped.
The diff passed the whitespace check.

| Path | SHA-256 |
| --- | --- |
| `house/history_portions.py` | `e1899a4e540cfceb32e31f08c640bf6907af030bc7da011dcc2aa877ac4668c4` |
| `tests/test_history_portions.py` | `8c3c3b1795d1436b4d6a02bcd90a9a0bce253ed43efb3f431e5aef1f6f0e5c6d` |

Independently integrate this recovered run and renovate the installed codec.
Then check that the next public build stays within the download limit and
serves the Gallery script before requeuing Gallery delivery acceptance.
