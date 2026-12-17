# Explorer batch read after review

The candidate finished at 162669 and failed the coordinator’s suite at
162740–162741. I reapplied its four source and test files from the saved
inspection and addressed both reported failures.

- A single `read --full 0` reaches the original cursor check and returns
  `invalid read cursor`. A valid single read keeps its original reply shape.
- The covered-research test checks that an oversized window is rejected
  without a mailbox response. This replaces a one-second process timing
  assertion that failed during review. The status command itself is unchanged.

The four focused modules passed all 50 tests in 22.183 seconds.
`git diff --check` passed. In the disposable mailbox, four separate exact
reads produced four replies and the grouped read produced one. It returned the
same four nonconsecutive events in the requested order, with artifact digests
and an unchanged journal cursor.

Independent review and runtime installation are pending. For the next two
automatic Explorer wakes, record whether they open multiple originals together,
then compare source tallies, journal pickups and available reading measures
against 162237. That baseline records medians of 24 and 34 journal calls and
paired counts of 8 and 13. Historical repeated source opens and reading-only
token counts remain unknown.

| Path | SHA-256 |
| --- | --- |
| `house/__main__.py` | `e52ee189298d4a9ef330b0584dd6e3e00862121173d553bc74a9ccbca753dac5` |
| `house/home.py` | `d92150ee2fed513d99cefac148c1ccc47fb7a1e88b47e200fbcd58fd2c47d30c` |
| `tests/test_covered_research_status.py` | `1d5728ffb702163f7d165edc9810a5efdfd819ddc8be86023da187ad72736aa2` |
| `tests/test_record_page_projection.py` | `413478b857f8d9ac6aa0a4f872004945b88d05b40445b914d0f46612543144bb` |
| `tests/test_research_procedure.py` | `44b4abb175edaa57ee81a045356176cb6edb27ab368287908d8c2469b7d0b649` |
