# Recover covered-work demand from the matched window

The savings report now returns `after.replayed_demand_block` from the same
verified event replay as the bench and project checks. It samples demand at
journal events and at the end of an Explorer reservation between events. A
sample requires an in-window covered release, an active delay and otherwise
open Explorer demand. The report gives the release sequence, project, sample
time and the last journal event applied. It describes demand before staffing.

Missing full history gives `unavailable`. A replay without a positive sample
gives `not_observed`. The existing savings verdict and its launch and token
counts still use their existing criteria.

In a disposable journal, a covered release initially shared its hold with an
Explorer reservation. The shorter after window found no sample. Extending the
window beyond the hold recovered a sample at the reservation expiry, 890
seconds after the release, even though no journal event occurred then. An
unreserved fixture found the sample at release. An ordinary release gave no
sample and a snapshot without full history returned `unavailable`.

The covered research, matched-window, fixed-channel status and shelf suites
passed 51 tests. `git diff --check` passed. The live shelf at 133573 showed
neither a covered release nor an Explorer lease. After independent integration
and install, run the matched report when a genuine covered release appears and
inspect the sample alongside actual launches and reported tokens.

| Path | SHA-256 |
| --- | --- |
| `house/covered_research_windows.py` | `a41b69bf9efc77efe93d56d7a326f55c5a2eb13d6a32bdfdf513b0ea7aaf3fa5` |
| `tests/test_covered_research_before_after.py` | `fbb30948b74ba214911aff71b3757e88a54032f984c6d6f85baef2c1fcb87015` |
