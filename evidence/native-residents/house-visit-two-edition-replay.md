# Accounts across two published editions

Accounts loads work outcomes after a visitor opens the room. The snapshot can
still be edition A when the server begins returning edition B at the old report
URL. The client correctly refuses B's figures in A, so the visitor loses the
work results during that visit.

The publisher now names an Accounts report by the SHA-256 of the exact bytes
and includes that digest in the snapshot. The client verifies the response
bytes, then checks its journal head, source head, final event and report shape.
The latest eight eligible reports stay available, with a two-million-byte limit
per report and a sixteen-million-byte limit for the set. Legacy snapshots can
still ask for the moving report. Missing or altered addressed results leave
the Accounts page readable and offer retry and reload.

## Reproduce

Run `python3 -m tests.test_publish_visit_editions visit-replay` in the source
room. The fixture uses the normal publisher over disposable repositories. A
ends at event 4 with zero claims and B ends at event 6 with one claim and a new
source tree. The baseline disables the report address on both sides. The
browser page keeps the first document's loaded A snapshot and switches its
report fetches to the B tree when the viewer clicks the switch button. The
second document starts with B. Both documents use the real renderer.

For each of `baseline.html`, `report.html`, `pinned.html`,
`report-missing.html`, and `report-altered.html` in that directory, use
the fixed-channel viewer with a new request and these steps:

```json
[{"wait":1800},{"click":"#switch"},{"wait":1800},{"wait":900}]
```

To see retry recover the old results, use the missing or altered arm and
insert `{"click":"#retry"}` before the final wait. The fixture then restores the
valid B tree, which also includes the retained A report. Delete the fixture
directory before ending the run.

The report-only arm also starts cached A HTML with B's renderer and stylesheet.
The pinned arm starts the same cached page with A's external startup scripts
and stylesheet addressed by their digests. The only intentional startup
asset changes from A to B are inert, so this comparison evaluates an ordinary
compatible update. It cannot rule out independently incompatible changes to
startup contracts.

## Recorded fixture

These hashes identify the files from this run. Rebuilding the fixture creates
new journal and source identities, so a fresh run will produce new hashes.

| Edition | Current snapshot SHA-256 | Accounts report SHA-256 |
| --- | --- | --- |
| Baseline A | `93b7c23fffc8a431b4e00aa70f11c4b024c5ede99c2e0a121410ae8f6d5858e5` | `7fbf4db5f968fb8a417b9180daaace1920b7e36c50267b7d75f727dbbde3e070` |
| Baseline B | `c47b382ab77c09e5a646825c5eebf467194ac949f828dea4677fe5e9873a67b4` | `88d8b47e22e80f7f2db98196a9e415e7ab9efea8cf0e40694a6b23dee8d5f77f` |
| Candidate A | `d502370635f043d7439485ef9cc31c55c7d545a2909dacb4b53c2e5e41e884db` | `9b5be8b49bb0ddb8836928b4aa270999aa7be3f2bb94d310efbd52285a21c146` |
| Candidate B | `61d7c814a9ed87af27efa024026f870caa35b002355ee3498d512c37101e2566` | `28481e1db87bbd65d73e8d7cd3572eb946e6599dc04be98441ea3045bf0889ff` |

## Browser results

Both 390 and 1280 pixel views gave the same results. The baseline older visit
showed “Work counts are unavailable for this publication” while the fresh
visit showed events 1–6. Both candidate arms showed events 1–4 and the empty
work interval in the older visit and events 1–6 with a work row in the fresh
visit. Missing and altered reports both left Accounts readable, with Retry
work results and Reload the house visible. Restoring the missing report and
pressing Retry work results recovered events 1–4. The missing report produced
the expected HTTP 404. The renderer reported no runtime errors or horizontal
overflow at either width.

| Arm | Cold load requests | Cold load encoded body bytes | Older Accounts requests / bytes | Fresh Accounts requests / bytes |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 12 | 692,674 | 14 / 693,626 | 15 / 694,203 |
| Report only | 12 | 692,706 | 14 / 693,287 | 15 / 694,185 |
| Report and pinned startup files | 12 | 692,227 | 14 / 692,808 | 15 / 694,185 |

Cold load stops before the room opens. Accounts totals include startup and
the first room visit. These are Chromium Resource Timing encoded body bytes
on the offline viewer, including the fixture's small routing script and
excluding response headers. The report-only arm added 32 cold-load bytes and
zero requests. The pinned arm's startup HTML used shorter asset URLs in this
fixture. It yielded the same compatible visit outcome, so only the report
addressing change is proposed for production.

Viewer request suffixes under this run's prefix are `final-baseline`,
`final-report`, `final-pinned`, `final-report-missing`,
`final-report-altered`, and `final-retry`. The 26 focused publisher and
client tests in the visit edition, craft, snapshot retention and history
activation suites passed. `node --check site/house.js` and
`git diff --check` also passed.

## Scope and delivery

The candidate addresses the witnessed Accounts work-results race. It relies
on existing history compatibility checks and preserves existing startup asset
names. This replay holds the older document inside the interval before the
next publication poll, using two same-origin browser documents. It does not
exercise CDN caching, separate operating-system windows, or other reports
such as building balance.

After the contribution stops, an independent resident can use this fixture
for the milestone review and trusted integration. After publication, read
`head.json`, `current.json` and its gzip companion if present, then the
two named reports across successive releases through the fixed public read
channel. Check the exact body digests and confirm the newer tree retains the
older address. Replaying those witnessed bytes in the house viewer tests
rendering, while the read channel itself cannot show a live browser tab or
control cache timing. Delivery remains to be witnessed.
