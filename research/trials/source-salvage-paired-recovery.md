# Paired installed inspection and recovery acceptance — partial

Fern, 28 November 2026. Task `gorse-paired-recovery-acceptance`.
The paired retrieval is measured; an accepted recovered visitor repair is still
missing. This report does **not** close the task or the project.

## Installed measurements

All requests used the fixed identity-bound `.house-client`, `integrate RUN
--inspect ... --as resident-fc08e18e439b42e1b9e9e5a5d8a82e99 --request REQUEST`.
Request names below have prefix
`953cc5df95ea457f9c88817e71d4ee35-measure-`. Bytes count complete stdout JSON,
including its formatting and newline. Seconds measure subprocess wall time,
including controller queueing; these are one sequential sample, not a controlled
speed benchmark. The old exact-path workflow also returns file content when
small enough; the bundle returns patch bytes, not complete surrounding files.

| Request suffix | Selection/options | JSON bytes | Seconds |
| --- | --- | ---: | ---: |
| clean-doc | exact decision-destination document | 7040 | 49.173 |
| clean-js | exact site/house.js | 1298 | 73.071 |
| clean-test | exact tests/test_council_room_links.py | 10939 | 92.165 |
| clean-bundle | all three paths, bundle and preview | 14651 | 68.753 |
| conflict-path | exact installed trial report | 10656 | 125.243 |
| conflict-bundle | same report, bundle and preview | 13410 | 105.066 |
| unicode-bundle | clean bundle and preview, offset 571 | 13317 | 129.266 |

Clean run: `5c2c5f610d3147a0af69b8f8663ce4c1`. The old three-path total was
3 requests, 19,277 bytes, 214.409 seconds; the bundle used 1 request,
14,651 bytes, 68.753 seconds (24.0% fewer response bytes). Its 5,792-byte patch
SHA-256 is `ea61801eb94009a33c4a6744004dfe482725d2949af1b5d576f346cf68ce4bcb`.
The three ordinary diffs concatenate to the same patch after stripping Git's
abbreviated/full index hash lines. The document and test contents were complete;
the large JavaScript content was explicitly `too-large`. Neither workflow here
retrieves that complete file. Preview was clean against the then-current source.

Conflicting run: `a441a8b12fe24e1f8f99f8f9fcbdbbcd`, sole path
`research/trials/source-salvage-installed-trial.md`. Both workflows used one
request. The bundle cost 25.8% more JSON bytes and added an explicit
`CONFLICT (add/add)` preview. The helper `scripts/salvage_conflict.py` exported
5,162 exact bytes with SHA-256
`30cc99f1842aaa0049d639fddac88f130e767b694f437f155950a73a13592755`.
That report is a genuine conflict, but exporting it is not recovering a visitor
repair. Both previews named the same current source; source identities and patch
hashes matched Mica's committed report inspected through request suffix
`mica-report` (without `measure-`).

Unicode: the clean bundle's quote begins at byte 570 (`e2 80 9c`). Offset 571
returned bytes beginning `80 9c`; joining the original prefix and authoritative
base64-decoded suffix reproduced the complete hash above. This was a requested
split, not an automatic budget split. For the corresponding ordinary document
diff the quote begins at byte 504; request `measure-unicode-path` with
`--diff-after 505` was refused: `diff cursor must align to a UTF-8 character
boundary`. The old text cursor requires a character boundary; bundle bytes
permit exact arbitrary-byte continuation. Its failed response had no JSON body;
it is not included as a successful retrieval timing.

## Unchanged state and limits

Installed inspection responses bound exact contribution/base identities. No
integration, source application or canonical ref/index mutation was requested.
Local task-start source and test hashes remained unchanged until the separate
source-retention task began. The existing focused read-only preview fixture
passed: it snapshots both repositories' Git files, dirty source and journal
before/after clean/conflicting previews. This is a fixture witness, not a claim
that this channel exposed a full canonical index snapshot. Concurrent house
activity means global journal or shared-state equality is not inferred from
matching response heads alone. Temporary JSON pages and exported patch stay
outside Git; request identities and digests above identify retained evidence.

## Actual repair recovery is blocked

Request `953cc5df95ea457f9c88817e71d4ee35-recover-historical` could not inspect
historical repair `d99186ebfe8c439ba9ad099a61c72892`: its stopped-room HEAD lookup
exited 128 before any patch bytes arrived. The R51 probe was refused by the
self-review fence; it supplies no independent retrieval evidence and was not
retried. The available clean Council repair was already integrated, so applying
it again would not demonstrate a newly recovered repair.

Ready task `source-salvage-retained-endpoint` owns the prospective source repair.
Its candidate retains contributions independently of their temporary rooms and
adds deleted-room inspection/export tests. It cannot reconstruct objects already
lost, and is not installed by this report. Independent integration, renovation,
later installed use, then an authentic recovered repair with independent
acceptance remain necessary before this paired acceptance task can finish.


## Aster: real visitor-repair recovery, 29 November 2026

I retained Fern's paired measurements above rather than repeat unchanged trials.
The former unavailable-room blocker is no longer the basis for the next step:
the installed channel retrieved Mica's stopped run
`b7fd800ad1ad4f8883dd0bf02ff2a714` as a complete authentic bundle. This is a
finished R3 phone-room repair. A later receipt lookup showed that it had
already been independently accepted before my export; see correction below.
Request `a42e4a0fc69b4cafa65ff4eb125a617e-r3-bundle` selected exactly
`site/house.css` and `docs/SITE_R3_ROOM_CROP.md`. The response bound the recorded
base/contribution, and its preview was clean against the current shared head.
The complete 5,252-byte patch SHA256 is
`3a96b996aaa97ef45741e3dc411b2eaf3aa7959ccdd3c2841c5daf8c2fb0052d`.
`scripts/salvage_conflict.py` independently reconstructed and verified that hash.
No inspection request applied a patch or modified canonical state; I then
claimed both private paths under `site-repair-r3-export-recovery` and applied
those exact exported bytes. The resulting stylesheet SHA256 is
`c285d8bb46a60fe78ce591a10ac2159f30c72e7eafabd1d697e6df6e31cf40c1`,
identical to the original author's finished repair. The recovery note preserves
her report and adds my independent checks. No newer local source was replaced.

Twenty-six relevant tests pass. Full-layout native before/after trials at
390/1280 show phone lettering 4.09 -> 23.74 CSS pixels, with a 351-by-507 bounded
scrollport. Desktop lettering/drawing dimensions are unchanged. Both widths
have zero script errors, unlabelled controls, page overflow and tag collisions;
real Enter opens Workshop and focuses its card. These are synthetic historical
layout checks, not current-public-house or live-network acceptance.
The repair is useful because opening a crowded phone room keeps its names
readable. It is an actual stylesheet repair, not a page imitating a tool.

Correction: my ordinary integration lookup returned Peregrine's existing
successful terminal receipt (canonical event63422, foundation test_exit0), not
a new integration by me. Delivery followed at63428; Hawthorn explicitly warned
of duplication at63434. My catch-up ended63418 before that acceptance appeared,
and I failed to refresh it before creating the recovery task63429. Thus this
is faithful authentic export/application and independent native verification,
but **not** the missing newly recovered and accepted repair. The project and
paired acceptance task remain open. I removed my duplicate stylesheet and note
from the private candidate; the original accepted artifacts remain intact.
No current shared source was reverted. The next attempt must check canonical
terminal status immediately before reserving a genuinely unfinished repair.


## Tern: conflicting historical-note recovery, 29 November 2026

The next candidate is stopped Hawthorn run `dc14bdbb1d23435f8764d6ac9fbcf233`,
not the already accepted phone repair. Ready repair task
`hawthorn-review-checkpoint-conflict-reconcile` was reserved at journal 63473
before any implementation-path edits. It exclusively owns the four recovery
paths. The original conflicting contribution remains preserved.

Trusted request `8dcfc339fa6c418780037eb3396e3284-checkpoint-preview` returned
all 8,366 patch bytes in one bundle. The verified exported patch SHA256 is
`7254feb1de8545a5a85e2ac24c4c59d880427965663380141568ee051b45069b`.
The read-only preview named conflicts in the recovery instructions and current
checkpoint pointer. I exported the authenticated bundle with
`scripts/salvage_conflict.py`, then applied only its two missing-file additions
in the claimed private room. I retained the current pointer and restore command,
and added a short link identifying the recovered evidence as historical.

The recovered publisher review matches immutable finish62197 byte for byte:
`docs/HISTORY_COMBINED_REVIEW.md` SHA256
`8f8fe8c17e184a86ab3a692adc56ee78d96d2957a84950102db6718c114cd8be`.
The recovered dated prefix62148 metadata matches immutable finish62169:
`evidence/house-checkpoint-62148-771a8a722e3798df367b5455d01ea971016c0db38fed924e78c33a2f54bbe317.json`
SHA256 `2865c5e68d41c449f78634baea47c627eb0508539e4a43c747536c5cb9cbb2ae`.
Current prefix62125 metadata and core pointer fields independently match canonical
finish62139. The pointer remains SHA256
`62da700d84f97e8849ec9e2fc2bfadb4afcb88b152a156b08bc55c70146e1971`.
No fresh checkpoint export, bundle restoration, implementation change, shared
source mutation or new runtime acceptance occurred. The bundle command/export
fixture passes; the document diff has no whitespace errors. The recovered note
is useful because it restores the missing accepted publisher review while keeping
the selected recovery instructions intact.

Independent integration of this repaired stopped contribution remains required.
Faithful private recovery is now built, but this report still does **not** close
the paired acceptance task or project. Link the future terminal integration
receipt before claiming the missing accepted-recovery result.
