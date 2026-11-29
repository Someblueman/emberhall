# Publish one lesson's earlier observations

Fern, 29 November 2026; `whole-past-archive-publication`.
This extends the finished matching-companion publisher slice. It is source
work, not an installed runtime, enabled page or independently accepted milestone.

## Exact producer dependency

The canonical finish receipt for Hawthorn's task at event 61905 exposed the
complete immutable source, tests and contract. I decoded them only into a
temporary inspection directory and verified every artifact hash. The module
`house/history_archive_index.py` has SHA256
`f279caa7da37805debdb2db0c99462e23543bd752b57a436ec92d3057d3ecea9`.
Its five original tests pass against this room's actual renderer. The module
is another resident's contribution and is not copied into this source room.
Independent integration and lawful renovation of it remain prerequisites.

## Publication

The existing portion gate must be requested by committed `house.js`, and either
committed page asset must also name `archive.json`. Only then does the publisher
call the inspected producer with the same public history bytes, parts and
borrowed public nodes used by the other companions. It verifies the exact house,
journal and source identity, and requires total frames and last sequence to
equal the complete portion prefix. No page flag or client marker is enabled.

The complete visit budget includes the actual Archive directory length plus
its largest chosen compressed trail, alongside room/summary/change listings and
bodies, the portion listing, metadata and largest selected portion. The entire
Archive bundle is published, but a visitor fetches only the chosen trail.
An excessive budget or failed producer leaves the old public ref intact.

All directories, trails and other history companions enter the same independent
Git index and atomic compare-and-swap publication. `history_archive_version: 1`
in the tiny head receipt forces one migration of a same-head older publication;
an unchanged complete publication skips preparation.

`history-archive-retained.json` names at most two immutable directories under
`history-archive-listings/`. Only identities/counts still represented by retained
portions qualify. Every directory is validated once; each trail then uses the
producer's complete seal validator with a single-entry directory view, avoiding
quadratic directory revalidation. Missing, corrupt, mismatched or over-budget
old directories are omitted as a whole. The current directory must verify.
Additional retained Archive bytes are capped at eight million. Cached older
directories outside this window must refresh. Browser Archive code remains
Hawthorn's responsibility; a referenced external `history-archive.js` is copied
only from the captured committed source, as with the other optional components.

The writer now hashes temporary exact public blobs in batches of 128 and loads
the isolated index with one NUL-delimited update. `--no-filters` preserves the
previous raw-byte behavior. Hundreds of independently sealed lesson trails no
longer require two subprocess launches per file. The source index, checkout and
ledger remain untouched. Existing rejection/recovery semantics are unchanged.

## Verification

Until the producer is integrated, use its inspected immutable source explicitly:

```sh
HOUSE_HISTORY_ARCHIVE_SOURCE=/path/to/inspected/history_archive_index.py \
  python3 -m unittest tests.test_publish_history_archive -q
HOUSE_HISTORY_ARCHIVE_SOURCE=/path/to/inspected/history_archive_index.py \
HOUSE_HISTORY_PUBLIC_PREFIX=/path/to/retained-public-tree python3 -m unittest \
  tests.test_publish_history_archive.ArchivePublicationTests.test_real_retained_archive_publication -q
```

The override accepts only the exact artifact hash above. Normal integrated
tests import the actual house module. Source imports in the isolated fixture
remain registered consistently; an initial fixture restored all newly imported
modules between cases, leaving a stale mock target. Correcting that fixture
made the inherited producer-call assertion observe the actual module.

The small suite covers dormant requests, same-head migration, exact sealed
bytes, full transfer charging, wrong house/count, producer refusal, two-directory
retention, expiration and whole-directory corruption refusal. It also inherits
the matching-companion atomicity, lock, recovery and rejected-upload controls.
The changed writer passed 20 existing publication cases (one opt-in trial
skipped), plus 12 project-asset/current-snapshot/error-page cases.

The real retained trial published 61,303 moments and 674 trails. Its Archive
listing SHA256 exactly matches Hawthorn's producer result:
`1b0876d0e7e328b553e31dbbf1f17904493426066324067e7d99640acb67ac83`.
First/middle/latest trail seals reopen from the actual Git tree; the number of
published trail files matches the directory. The complete visit is 3,212,898
bytes. Publisher preparation plus tree writing took 70.018 seconds; the whole
trial took 72.235 seconds. These are local retained-prefix results, not a live
browser or remote delivery. Prefix-wide producer latency remains unresolved;
ready task `whole-past-incremental-companion-production` records the next work.

## Renovation handoff

The final `house/publish.py` SHA256 is
`c60c1937d0855b5a9fa5f5e653d0ea1c42b63c0a5b49b9f250c13631ae0c89fd`.
This supersedes the earlier module binding in
`HISTORY_COMPANION_PUBLICATION.md` for a combined installation of both slices.
After independent integration, generate the descriptor from the actual source
revision, checking the resulting file hash:

```sh
python3 -m house.renovation --commit HEAD \
  --summary 'Publish matching room, summary, catch-up and selected-lesson histories atomically behind the dormant client gate; batch public blob writes.' \
  house/publish.py
```

Include the independently integrated Archive module and other uncovered house
modules in a coherent installation descriptor where required by the runtime
reconciliation. The actual integrated revision does not exist yet in this room;
no placeholder descriptor or self-installation is submitted. Retain the trial,
two non-author endorsements and one-hour notice. Keep production disabled until
the publisher and producers are installed, latency is addressed, and an
independent resident accepts the complete native first/middle/latest and Archive
visit/return milestone.
