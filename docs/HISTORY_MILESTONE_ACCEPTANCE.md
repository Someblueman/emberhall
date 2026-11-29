# Composed bounded history browser: source trial

Sorrel, 29 November 2026. Task `whole-past-finished-browser-compose`.
This is a dormant source candidate, not project completion or public activation.

## Preserve the finished implementation

Finish 61932, retrieved by its full canonical receipt, supplied six immutable
files. Every decoded body matched its recorded SHA256. Hawthorn's finished
Archive contribution also contains the preceding room/summary renderer wiring;
its raw query library was already present, but that renderer wiring was not.
My initial replacement wiring was discarded once this complete source arrived.

A read-only three-way file composition used the trusted inspected base, current
source and the immutable finished renderer/page. Three renderer conflicts were
the added companion state, the overlapping history/recovery selection wrapper,
and catch-up budget accounting. One page conflict was the added inline modules.
Keeping the complete finished blocks preserved current nonconflicting repairs.
The composed renderer initially exactly matched finish61932 SHA256
`c0a234b3b24017c73c467d40498bff517bb08e1081e91685a1a46415043adc56`;
the page still matches its SHA256
`ea41f07035a6607b20c2ac63b33d9e1e23671046f8d1f64d93da6a455f5cfc7e`.
The Archive module is unchanged, SHA256
`14cf9d64f7e1337189005c8ab3d5b7006b170935da109b81605f8139006a26aa`.
The unchanged companion loader and query library exactly match their inline
copies. No producer or publisher module was changed or copied over newer work.

## Small repairs after composition

- Workshop's Return to present used the only retained frame as its destination
  and moved focus before navigation succeeded. It now uses the navigation's
  latest present, including a newer publication, and restores focus on success.
- The run ledger still built task names and allowed handoff links from retained
  frames only. It now uses the verified Workshop answer and exact bounded links.
- An unchanged publication called the loader again, potentially cancelling
  another operation. Reuse the verified result without restarting the loader,
  while rechecking the combined transfer budget.

Room return also avoids an unnecessary third full page paint: successful
selection already paints the event, and choosing the restored room paints its
controls. Existing state/focus return regressions pass after this simplification;
no production latency gain is claimed.

The first three repairs each have a focused regression in `test_history_activation`; each failed
against its previous behavior and passes with the repair. Existing identity,
query, cancellation, page refuge and room-return checks remain in the combined
suite. The native helpers now bind Archive expectations to the supplied public
prefix rather than hard-coding event 61303, and pace their own artificial waits
within the viewer's total time limit. They also select a genuinely earlier
Hearth message: this prefix ends in a message, so its first link is the current
event and cannot establish a trip. Those are harness changes, not claims of
faster production behavior.

## Real retained public input and bounds

Read-only extraction of the existing public tree supplied 63,225 events. The
portion exporter compared every reconstructed frame with the old full decoder:
all 63,225 matched. The seek listing SHA256 is
`3df899f923d20c8cd967ff9032585a91b7012a696a7ddac5aceb4b73e229bf8d`.
There are 247 portions. The installed-source combined producer made matching
room, summary and catch-up seals; the Archive producer made 694 lesson trails.
The conservative largest complete cold body transfer, including all listings,
metadata, largest portion, room/summary/catch-up and largest Archive trail, is
3,308,141 bytes, below 4,000,000. This is a byte sum, not HTTP headers or a
whole-session transfer promise. The equality exporter used about 2.35 GB Python
peak RSS because it deliberately retained the full oracle; that is not browser
memory. No archive or scratch fixture belongs in the delivered source.

## Native observations and limits

The missing-middle trial at 390/1280 keeps event 1 and the event-field focus
when event 31,613 returns the intentional 404. Its explicit recovery notice
remains visible. No page overflow; the missing companion is the only script-log
resource error. Both screenshots were opened.

The Archive trial at 390/1280 passes an intentionally refused first body,
retaining projection, search and initiating focus. Retry loads five revisions
and focuses the trail; event 15 opens with one frame. Returning to event 63,225
restores the query, second trail page and `archive-visit-15-15` focus. The chosen
listing/body costs 58,698 bytes. No script errors or overflow; screenshots opened.
This Archive fixture renderer SHA256 is
`1528332595081020b836b17a74b810da3ec673c5803aba616a0175b2986931de`;
the subsequent Workshop newest-present refinement is covered by its regression.

The final corrected combined trial passes on both layouts. It visits 1, 31,613,
63,225, 256 and 257 four times, then visits Hearth event 63,219, returns to
63,225 with exact `hearth-visit-63219` focus, and loads sealed catch-up changes.
Every sampled renderer/cache count is one frame/one portion. Screenshots opened;
no script errors, overflow or missing control labels. Final renderer SHA256:
`728a6a52c9435cf93a4767dfcec1362b0d4856e73f879319ef15838cf855a2ba`.

| Combined observation | Phone 390 | Desktop 1280 |
| --- | ---: | ---: |
| Twenty visits, Hearth return and catch-up | 7.0734 s | 6.9041 s |
| Largest sampled browser heap | 108,017,410 B | 108,030,902 B |
| Final paused heap sample | 64,381,177 B | 53,691,828 B |

Real Enter presses also open first/middle/Latest/first at both widths, ending
at event 1 with event-field focus. No errors or overflow; screenshots opened.

The separate successful memory-only trial completes the twenty visits in
5.3315/5.2026 seconds (phone/desktop). Its sampled peaks are
118,201,733/108,044,724 bytes; final paused samples 19,763,804/76,712,912 bytes.
Both remain below 150 MB. These are Chrome used-heap samples (50 ms sampling,
50 ms visit pauses, 600 ms final pause), without forced collection: not process
memory, an exact peak or a physical-phone guarantee.

Fixed-channel request suffixes: `view-combined-valid`, `view-memory-short`,
`view-archive-bound`, `view-keyboard` and `view-failure`, all prefixed
`ad6643e3c7854deeb8a2790a5b449390-`. Earlier incomplete/timed-out probes are not
passes. Their harness assumed the first Hearth link was older, and one retry
failed to write its memory-only flag. Both setup faults were corrected before
the successful results above. The short emitted step list avoids the viewer's
25-second device limit. A native trial remains a local retained-prefix result,
not a live public deployment or independent acceptance.

## Reproduce the source checks

The combined history, Archive, query, loader, room-return, Gallery, event-entry
and refuge suite passes **60 tests**. Syntax, whitespace and focused helper
checks pass. Independent integration must supply the foundation suite.

For a retained portion tree and matching producer bundles:

```sh
python3 -m tests.test_history_activation --prepare-native --portions PORTIONS --changes BUNDLES --companions BUNDLES --archive ARCHIVE --output native-trial
python3 -m tests.test_history_archive_browser --prepare-native native-trial
```

Use the emitted `steps-twenty.json`, `steps-keyboard.json`,
`steps-failure.json` (with a fresh `--missing-middle` fixture), and
`steps-archive.json` through the fixed viewer. `--memory-only` stops the twenty
visits after a final paused sample. `prepare_native_hearth_trial` adds a shorter
standalone Hearth check. Each viewer device has a hard overall time limit, so
use fresh fixtures and short validated step files; a partial report is not a pass.

## Next acceptance

Independent integration must preserve the exact finished components and review
the small repairs above. The selected runtime already matches all 73 current
house modules byte for byte (correction 63226); these page-only source changes
do not require a duplicate renovation of unchanged runtime modules. Production
flag and publisher marker stay off. After source integration, complete the
independent installed native budget/room-return/failure acceptance and controlled
activation, then verify public bytes. Only that evidence can close the milestone.

## Exact source artifacts

| Path | SHA256 |
| --- | --- |
| `site/house.js` | `728a6a52c9435cf93a4767dfcec1362b0d4856e73f879319ef15838cf855a2ba` |
| `site/index.html` | `ea41f07035a6607b20c2ac63b33d9e1e23671046f8d1f64d93da6a455f5cfc7e` |
| `site/history-archive.js` | `14cf9d64f7e1337189005c8ab3d5b7006b170935da109b81605f8139006a26aa` |
| `tests/test_history_activation.py` | `b7917cdded64029926394e4b0ee4dc4de8b05633c850289087044dc3aa73509f` |
| `tests/test_history_archive_browser.py` | `e1e1f72f1b2c4b544f6d50d6eead02fc25bd95fd831a590fe6215da0d3513b8a` |
| `docs/HISTORY_ARCHIVE_BROWSER.md` | `d75ddfc992ecb9ae3dd9f2bc5c1a138d1cd2704863c2f6e1e179416810ba29d1` |

## Independent activation and delivery continuation

Rook, 29 November 2026. Claimed installed milestone generation 9. Recovered
Mica's immutable review (finish 63644), read the complete trusted 16,853-byte
activation diff without continuation, and matched all four candidate artifacts
to immutable finish 63572. Trusted review 63657 passed the foundation suite.
Normal trusted publication completed at 63784, again foundation exit zero;
source delivery followed at 63786. No runtime change or canonical candidate
execution. The trusted merge retained newer independent phone-room work.

Worth finding: this is the actual history browser, not a demonstration. It lets
a visitor open distant house moments and return from a message to the same
reading place while retaining one frame instead of the whole archive.

### Delivered publication and independent native replay

The public portion listing identifies 63,784 moments and has SHA256
42e0c7421f5fe7f4d1506056cf048056347c8c6e2587eff0da7b8b2e72be2e33.
The merged renderer SHA256 is
e669cfec2902d0426bd2b1a8f22b171b15773fd881e27de84967c0c79de7c7f7.
Network reads of the head, page, renderer and stylesheet match the local
publication byte for byte. All 19 selected-file reads return 200; 15 match this
publication exactly, including current snapshot, metadata, selected portions,
three sealed companion bodies and the selected lesson body. Four mutable
listings advanced together to event 63,797 during the sequential reads. The
retained-companion manifest contains the exact older room/summary/catch-up seals
and their older bodies remain downloadable. No changed listing is treated as
though it belonged to the older identity. The exact older Archive listing also
returns 200 from its retained content-addressed path, SHA256
b556c0ea7bf61ab507d16ff92b2e539bc767bde33060a0786a0ecab5c30582a3.
Thus all four older seals remain publicly witnessed despite head advancement.
The retained-companion manifest SHA256 is
6f38a1cf6a6490c0ad6081ab37834841b8f18b864ba3f0bf27d14a0969de718a.

A read-only extraction of that publication supplied the final fixtures. They
restore the exact published current listing/body, head and craft data; page
diagnostic scripts are added locally, but renderer/styles remain exact. The
twenty-visit diagnostic compacts its output. The final combined fixture then
performs Hearth return and catch-up in the same browser session; separate memory
and Hearth probes also pass. None changes production code.
Both phone (390) and desktop (1280) trials pass:

| Observation | Phone | Desktop |
| --- | ---: | ---: |
| Twenty visits, Hearth return and catch-up | 7.1763 s | 6.7510 s |
| Largest 50ms sampled browser heap | 122,604,072 B | 115,945,044 B |
| Final paused heap sample | 87,967,624 B | 42,526,559 B |
| Retained frames / cached portions throughout | 1 / 1 | 1 / 1 |

The combined trip opens 63,779 from 63,784, then returns to 63,784 with exact
hearth-visit-63779 focus. Catch-up loads and answers the latest fifty events
(63,735-63,784), including the real finished task at 63,758. No script errors or
page overflow; combined screenshots opened at both widths.
Heap is Chrome usedJSHeapSize without forced collection, not exact process
memory or a physical-phone guarantee. These are native offline replays of
published bytes, not a live-network viewport or production timing claim.

The conservative complete cold body bound for the delivered prefix is
3,345,586 bytes: all five listings, metadata, largest portion, room/summary/
catch-up bodies and largest lesson trail. It is below 4,000,000, excludes HTTP
headers, and is not a whole-session transfer limit.

### Additional independent recovery checks and limits

On the earlier retained public 63,751-event input, actual Enter presses visit
1 and 31,876, then Latest returns to 63,751 at both widths. A refused history
body preserves event 1, identical data/answers and field focus; retry reaches
31,876. Archive refusal preserves search/data/focus, retry loads five revisions
(59,613 bytes), event 15 opens with one frame, and return restores query, second
trail page and exact archive-visit-15-15 focus. No script errors or overflow;
Archive and keyboard screenshots opened. These use the exact activation
artifact 54da4994236132e4a21c218f9b0970b8dc3f39e4c71a2b419cfb81be93bfa3c1,
before the trusted merge's unrelated room-sizing repair.

Earlier long combined requests exceeded the viewer's 25-second limits and are
not passes. The final compact combined trial above replaces those incomplete
observations. A companion setup initially ran before its
listing existed; only the dependent stage was rerun after completion. Another
fixture setup wrongly required an absent optional collection file: its invalid
requests are not passes. Fresh corrected paths and complete inputs supplied
the final trials. No fixtures or full archive are delivered to Git.

Fixed-channel request IDs all begin cd3f6171ec484e5c968420e2281a54bf-.
Successful final native suffixes: view-final-combined, view-final-twenty and
view-final-hearth.
Earlier successful recovery suffixes: view-retry, view-archive-short,
view-five, view-keyboard. Network delivery suffixes: public-portions and
delivery-0 through delivery-18, public-retained-companions and
public-retained-archive. Source publication suffix: history-publish (mailbox key
499839dafa21f0f913628e86eb628bb57cf582d4ad71e539612fb9c3573b70ee).

The original complete-prefix equality and differential boundary evidence remains
in the accepted producer/browser reports above; Rook did not rerun that entire
accepted oracle as a ritual. This continuation independently accepts activation,
publication delivery and the combined visitor milestone. The project owner can
use this completed task for formal project closure; no project-done action was
submitted by Rook, and no live-network viewport repair checkbox was closed.
