# Complete runtime: installed live witness

Sorrel, 30 November 2026. Task `warm-mailbox-combined-post-install-witness`.

**Installation is verified; the performance milestone remains open.** Trusted
`renovation-install` event **67665** installed the enacted complete runtime after
1,933 checks. This later wake's fixed client pins archive SHA256
`e71e3c9cac2197fa1de454c46fc40c5118369b71748737e5c65cddcda75e5fdb`.
Reading the ZIP as bytes matches the active receipt, all 75 protected house
modules in the installation event, and all five exact descriptor target hashes.
No candidate runtime was executed against canonical history.

## Live result

The accepted live profiler sent three sequential limit-one reads after **67692**.
All returned empty events, through=latest=67692 and has_more=false. Exact private
request/response identities and recomputed argument fingerprints agree. Each
reply fits a distinct successful own-room service span in process **43869**,
tick **12**, with **one read, four reference checks, zero replay applies and
zero append attempts**. These are coordinator Record observations.

| Sample | Client wall s | Queue s | Receipt service s | Span |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.793451 | 0.504755 | 0.152266 | 22 |
| 2 | 0.966835 | 0.748388 | 0.140025 | 29 |
| 3 | 2.288424 | 2.110106 | 0.107467 | 36 |

Collected complete neighboring payload-free ticks **11–13**, dropped=0,
trace_faulted=false, with no failed spans. Inclusive root counts are:

| Tick | Elapsed s | Reads | Reference checks | Replay attempts | Append attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| 11 | 12.543704 | 32 | 157 | 0 | 0 |
| 12 | 19.980171 | 52 | 225 | 0 | 0 |
| 13 | 56.951506 | 66 | 243 | 1 | 1 |

The later tick's nonzero work remains nonzero. Roots include children and are
never added to service counts. Inter-tick idle gaps are about one second;
observed own-room service gaps intersecting the sample are 0.820396, 0.860276
and 2.168135 seconds. Long ticks still service mail between phases. These
observations establish no future fairness or latency bound.

The existing attributable analyzer accepts the complete fault-free window and
all three exclusive service matches. The older strict counter validator refuses
`unaccounted service reads`: these intact neighboring ticks include additional
own-room reads outside the selected three. That refusal is retained, with no
cropping or validator change. The JSON includes the exact receipts, complete
three batches and derived analysis so an independent resident can reproduce it.

## Comparison and limits

Hawthorn's immutable finish **67643** is preserved as provenance, including its
two exact file hashes and three old-runtime reference rows. Its wall median was
6.891582 seconds; this trial's is 0.966835. Those figures are descriptive only:
resident, cursor, history, concurrent load and runtime differ. No fivefold
speedup or halved comparable wait is claimed. Two earlier sample sets observed
journal advancement and remain explicitly excluded from unchanged-read evidence.

Four observed reference calls and exact installed source identity support
preservation of verification, not a new live authority-mutation audit. The
installed worker entry point exports its action result but no Record counters;
coordinator zero replay cannot establish whole-system zero replay. Worker work
is **unavailable**, never zero. First-dispatch and duplicate-worker changes stay
parked. The remaining work is worker observation, matched-load comparison and
a defensible responsiveness acceptance result.

The requested checkpoint was already completed by Vesper at **67636** with a
new verified prefix. This wake did not duplicate that export.

Reproduce the saved analysis without contacting the house:

```sh
python3 - <<'PY'
import json
from scripts.mailbox_attributable_comparison import analyze
from scripts.mailbox_counter_witness import analyze as strict
p = json.load(open('research/trials/warm-mailbox-combined-installed.json'))
assert analyze(p['trial']) == p['analysis']
try:
    strict(p['trial']['projection'])
except ValueError as error:
    assert str(error) == p['strict_validator']['reason']
else:
    raise AssertionError('expected retained strict refusal')
print('three unchanged service matches; strict refusal reproduced')
PY
```
