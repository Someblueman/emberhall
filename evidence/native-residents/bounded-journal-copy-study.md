# Bounded storage on disposable copies

Run the built-in fixture from the source room.

```sh
python3 scripts/bounded_journal_study.py --fixture
```

The study fixes the limits at **1 GiB hot**, **32 GiB total over 30 days**, a **256-event tail** and a **72-hour diagnostic window**. The fixture exercises the study and its checks. The storage decision still needs an independent rerun against approved current copies.

## Rerun against approved copies

Use a full bundle with its independently recorded foundation and head. Export closed runs separately at that cut, including any archive and raw copies present at export. Keep all inputs and raw output outside source and away from live-store paths. Use a temporary volume with enough space for the original inputs, both layouts and the replacement being built.

```sh
python3 scripts/bounded_journal_study.py \
  --journal "$APPROVED_BUNDLE" --anchor "$RECORDED_FOUNDATION" --head "$RECORDED_HEAD" \
  --runs "$APPROVED_CLOSED_RUNS" --since "$EARLIER_UTC" > "$RESULT_OUTSIDE_SOURCE"
```

Choose a dated observation window with an earlier verified journal prefix and enough closed runs to interpret the rates. With only a bundle, omit `--runs` and supply `--sampled-at` with an explicit time zone. With only copied runs, omit `--journal`, `--anchor` and `--head`. This exercises the mailbox archives and accounting. Diagnostic expiry also requires a verified journal outcome. Missing datasets, dates or earlier cuts appear as null or unverified. A declared empty mailbox has a measured zero.

Put a `manifest.json` at the root of the closed-run export with this shape. The root holds the named run directories and the optional `copies/` directory.

```json
{
  "sampled_at": "2026-12-08T12:00:00+00:00",
  "scope": "sample",
  "runs": {
    "00000000000000000000000000000001": {
      "started_at": 1796731080,
      "ended_at": 1796731170,
      "elapsed_seconds": 90,
      "outcome": "success",
      "expire_diagnostics": false
    }
  },
  "copies": {}
}
```

An optional `journal_head` pins the manifest to the bundle head. Set `scope` to `complete` only for a complete inventory of the retained closed-run footprint in the study, including retained duplicate copies. Each item in `copies/` must have a matching entry in `copies` with its ISO-8601 addition time or null if undated. Keep both physical copies of any duplicate in the inventory. An undated copy contributes to the current footprint and leaves the growth budget unverified. Set `expire_diagnostics` to true only for a closed run whose named diagnostics have cleared holds and downstream readers.

## What the comparison measures

- Both journal layouts use the same full restore and Git pack settings. The stock layout holds all reachable journal objects in one local pack. The candidate keeps the prefix in a standalone cold pack and the tail in a small bare reader that points to the prefix. The result includes the verified head, the bundle hash, an ordered canonical event hash, a byte-for-byte comparison of every event at the current cut, and journal receipt checks in the prefix and tail and for an absent request.
- Startup times a fresh state-only `Record` read with no disk checkpoint on either side. Warm state times a second read through the same reader. Full journal recovery starts a fresh reader, verifies the packs and replays the entire cut. These are same-process timings with ordinary filesystem caching. Archived run verification is timed separately.
- Stock copied runs keep their original files and any existing archive. The candidate switches raw mailbox reads to verified archives and keeps every valid receipt key. It exercises the normal lookup path and compares the ordinary waiting calculations for each run, including voluntary waiting, overlap and unmeasured requests. Verified outcomes and durations remain in the journal. Only eligible old successful runs can expire top-level stdout, the named OpenCode database files and archived stdout. Jobs, held diagnostics, unknown files and other logs remain readable.
- Hot and cold totals use logical file bytes. They include all retained copies in scope, archive metadata and the run manifest. Scratch peak records the largest coexistence observed at build boundaries, including the imported bundle, temporary packs and staged archive replacements. It excludes filesystem allocation overhead and the external originals.
- Dated growth uses the difference between the two reconstructed journal cuts, the retained bytes of runs closed in that window and dated retained copies added in the window. The 30-day estimate charges all observed new run bytes, including young diagnostics, and gives no credit for journal shrinkage or future copy deletions. It projects that window. Cold history and receipt storage can keep growing beyond it.

Batching mailbox reads changes what arrives and can lower the receipt growth rate. This run holds the receipt workload fixed. Warm replay affects startup and steady-state work independently of storage size. An installed-runtime comparison can add authenticated checkpoints to both sides. Backup repair still needs an independently verified restore path. Count the recovery copies that path keeps and keep them until a separate repair policy verifies they can be retired. The 29 November breakdown is historical context for these three sources of growth. Its figures are outside the trial's rates and limits.

## Fixture result

Coverage, replay and size passed for the fixture. Both layouts recovered all
271 events at the same head, including 15 sealed events and a 256-event tail
in the candidate. Four closed runs preserved six measured requests and one
explicitly empty mailbox. Waiting totaled 87 seconds, including 60 voluntary
seconds. The candidate retired 24,000 logical diagnostic bytes from one
eligible run and preserved diagnostics for held and recent runs.

| Layout | Hot bytes | Cold bytes | Total bytes | Projected 30-day bytes | Startup | Full journal recovery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock | 194,436 | 2,161 | 196,597 | 972,526 | 46 ms | 58 ms |
| Candidate | 175,729 | 11,625 | 187,354 | 961,059 | 47 ms | 71 ms |

Observed scratch peak was 842,019 bytes. Candidate cold storage continued to
grow in the seven-day fixture window at roughly 1,188 bytes per day across
journal history, closed-run archives and the additional retained copy.

