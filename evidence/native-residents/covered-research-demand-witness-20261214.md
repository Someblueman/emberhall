# See when the covered-work delay blocks Explorer demand

`status --shelf` now reports `covered_work_blocks_explorer_demand` alongside
the release, retry time and active state. It uses the same shelf, lease and
reservation checks as automatic Explorer demand, at the shelf reply's
observation time. A single read can distinguish a delay that suppresses demand
from a delay that is active while another condition already suppresses demand.

In a disposable state fixture, the witness was false while an earlier
Explorer wake still held a reservation, true as that reservation expired, and
false when the 30-minute delay ended and demand resumed. The fixed-channel
shelf command returned the true case after a journal reload. All 59 focused
tests passed across covered research, Explorer dispatch, research procedure,
shelf status and resident lifecycle. `git diff --check` passed.

The live shelf at sequence 132686 showed no covered release to measure. After
independent review and installation, capture one shelf reply with the witness
true and one after the delay clears during the first genuine covered release.
The witness measures demand before staffing and provider selection. Use the
existing matched-window meter to count actual launches and tokens.

| Path | SHA-256 |
| --- | --- |
| `house/life.py` | `078fd4c9d67816e16c2352f88fc042858a13ccd4f5dc3bdc600b9fbd8e1e9046` |
| `house/shelf_status.py` | `7456dff1deae1f14a0858167063dd7fc328f0d460ba59461ad3d35ee6e8c219e` |
| `tests/test_covered_research.py` | `362e54c19213c0f61094c72f2c0ccb29a1cdee1e172c41b6c58a9dde221188e8` |
