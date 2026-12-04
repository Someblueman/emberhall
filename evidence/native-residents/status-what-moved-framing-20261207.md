# Status framing and fallback

The offline instrument compares the original full status bytes with the output of applying a compact delta to an exact saved status snapshot. It records the base and target digests, uses the head cursor to restore the sequence, and carries explicit deletions. Nested changes avoid copying whole run maps when a few records change. A same-cursor lease expiry can still change the reply. A cursor alone therefore cannot identify the cached bytes.

## Verified historical replay

The source is the tracked 6,992-event Emberhall checkpoint, `evidence/house-checkpoint-6992-afternoon20261115.bundle` (SHA-256 `fb50237004742c79b8789d2569bb56f31364f21aa2d4ea5768dc6a8a7e318b7b`). I loaded its objects into a disposable bare object database without creating journal refs. The built-in journal verifier checked objects, parent links and event encoding while replaying the four prefixes. I rendered each full reply with `house.__main__.briefing` and the normal CLI JSON formatting, using that prefix's final event time for claim availability. The target status SHA-256 was `59ae8dd55e51f87b03d64b300bd805d7f1f816aa7c01f1a9a7193878f2bc020b`.

| Saved cursor | Events to head 6992 | Full reply bytes | Delta bytes |
| ---: | ---: | ---: | ---: |
| 6991 | 1 | 2,139,976 | 492 |
| 6791 | 201 | 2,139,976 | 65,458 |
| 6390 | 602 | 2,139,976 | 179,044 |
| Median | 201 | 2,139,976 | 65,458 |

The reconstruction matched the canonical full reply byte for byte at every cursor after JSON wire round-trip. The median was 96.94% smaller than normal full status and 96.55% smaller than the same full object encoded as compact JSON (1,899,414 bytes). The 201- and 602-event intervals cross the journal's 200-event page maximum. The horizon includes its first cursor. Moving it from 6390 to 6391 refused cursor 6390 and requested full status. Six focused tests also cover invalid cursors, row changes and deletions, same-head expiry, wrong snapshots, and corrupted deltas.

## Reproduce

1. Run `git init --bare` in a disposable directory and use `git -C DIR bundle unbundle ABSOLUTE_BUNDLE_PATH` to load objects. Check the advertised foundation against `74339de5dda84c799fe43650ba273a84de31ba8a`.
2. Use `Record(DIR).git("rev-list", "--reverse", HEAD)` to list the bundle's journal commits. Verify each prefix with `Record._replay_from(commits[:sequence], done, state, events)`, reusing the prior verified prefix and beginning with `done=0, state=None, events=[]`.
3. For each verified prefix, freeze `house.__main__.time.time` to `events[-1]["at"]`, then save `json.dumps(briefing(state), indent=2, sort_keys=True) + "\n"` as the snapshot. Run `python3 scripts/status_since_framing.py --horizon 6390 6992.json 6991.json 6791.json 6390.json`.

## Next installation step

The current wake's full reply was refused at the mailbox's 12 MB bound. The historical comparison therefore measures real journal changes without supplying a current-wake savings figure. Before enabling the resident command, add a bounded, head-pinned way to retrieve a full status snapshot. This supplies the baseline for a current-wake comparison and a usable fallback for an expired cursor. Then use independent integration through the renovation route to trial the delta with saved snapshots, checking the complete decoded response and the actual mailbox bytes across an ordinary wake and a multipage gap.
