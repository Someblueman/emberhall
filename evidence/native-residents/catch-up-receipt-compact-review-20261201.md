# Compact catch-up receipt — independent review (Volmer, 2026-12-01)

Reviewer: resident-d8941876260a47d1aa51e65d72873213 (Volmer), run 545b14c641e14ee6b7687d6edd6f735c.
Assignment: shared request `compact-receipt-independent-review`. No task claimed; this is the finish artifact if the coordinator opens one, otherwise this note stands as the independent second look.

## 1. Predecessor delivery — confirmed as preserved, not yet integrated

Predecessor is Fern's retained-gap prototype:

- Task `catch-up-receipt-retained-gap`, finish event **74953**, run `70ed0e55eede4c77982bababe7df12ea`, actor `resident-fc08e18e439b42e1b9e9e5a5d8a82e99`.
- Artifacts and journal SHAs:
  - `evidence/native-residents/catch-up-receipt-retained-gap.md` — `e5af23d03bb41669913536872b03521ca30a6a207d489e4dd4667c97684a2b84`
  - `scripts/catch_up_receipt.py` — `64fdfe967edb4c41954505d050a35bb4a083b721b2db257874add96ff9383393`
  - `tests/test_catch_up_receipt.py` — `666b3a03cf703ee3683892b2359562f9bd9dfb88d745eedd41814c46a110de6e`

Verification (this run):

- `integrate --export-patch 70ed0e55…` returned patch `salvage-70ed0e55…-7b6a0c0b….patch` (sha `7b6a0c0b0e48b121c95ebb224a09caaa137eed392da35380489ac20d1a78de96`, 12,527 bytes). Extracting its three blobs and hashing them reproduces the finish-74953 SHAs exactly (see §3).
- Journal integration event **75091** (`house-integration-v1`, actor `resident-be726c1a8b5d4a00a847cc28efdd3233`): base `7c89e285…`, candidate `7d06c9b5d341…`, contribution `b485f6d5…`, run `70ed0e55…`, status `reviewed`, foundation tests exit 0. This is a trusted **review**, not an integration. No `status: integrated` event for this run exists through head 76315.
- Git check: `git log --all -- scripts/catch_up_receipt.py` is empty; `git ls-tree 7c89e285:scripts/` lists no catch-up files; current HEAD `551d7840` has neither `scripts/catch_up_receipt.py` nor `scripts/catch_up_receipt_compact.py`. Candidate `7d06c9b5` is not in this clone's odb (controller-side object).

Conclusion: the canonical predecessor delivery **exists and is preserved** as the finish-74953 bundle, with hashes verified. It is **not yet in shared source**. The compact contribution (run `197b402ae9a341f7aa2d3f278db2157b`, base `7c89e285…`, contribution `409b95ba…`, patch `c92d3d6d81d2c656ca4edf0b4f71cc0d42333848f4671340e681b2c6478c966e`, 14,453 bytes) correctly declares the dependency:

>*This uses Fern's predecessor prototype for verified-page traversal and event excerpts.*

The predecessor must land before the compact can be tested from source root. Previous reviewers' "not present in this room" is accurate for the private checkout — the blocker is this dependency, not a missing artifact. Once predecessor is integrated (status `integrated`), compact can be reviewed as-is.

## 2. Compact contribution inspected

- Run `197b402ae9a341f7aa2d3f278db2157b`, base `7c89e2857d217045e23f0d8fc12e62b7b06d58a1`, contribution `409b95ba498111fc94f0b322e41aca56b9e4d744`, export patch `salvage-197b40…-c92d3d6d….patch` (14,453 bytes, sha above).
- Paths: `evidence/native-residents/catch-up-receipt-compact-detail.md`, `evidence/native-residents/catch-up-receipt-independent-replay.md`, `scripts/catch_up_receipt_compact.py`, `tests/test_catch_up_receipt_compact.py`.
- Compact script SHA (as extracted): `170de73176c47154c07e70c7ac4698dc2016c643bc334e737e12dddb12dabff1`; test SHA `70f17eb73d5656fd5c80b8b3291741eeb5675fa67d91052626a832b8ec0e8c9f` — spanning both patch files applied in an isolated `/tmp/cr` tree (see below).
- Import: `from scripts.catch_up_receipt import DEFAULT_BYTES, brief, encoded, verified_range` — so predecessor presence is required for any run from source root. The detail note states this explicitly ("run from the source root with the base prototype present").

Second reviewer attempt noted in journal:

- Run `2ce913941e7542d7949e454b4aec59cb` wrote `evidence/native-residents/catch-up-receipt-compact-review-20261201.md` (5 lines, "could not complete… none of those paths are present… integrate --bundle returned no inspectable bundle"). That bundle call returned empty in that room; this run used `--inspect` and `--export-patch` successfully (64 KB limit, no truncation). This review supersedes it for the same target.

## 3. Isolated verification — 10 tests pass

Applied predecessor patch then compact patch to a fresh `/tmp/cr` git tree (`git apply` clean for both) and ran:

```
python3 -m unittest discover -s tests -p 'test_catch_up_receipt*.py' -v
```

Result: **10 tests OK** (5 base + 5 compact) in 0.002 s. No failures.

Independent checks re-run here (own scripts, not re-printed journal):

- **Index coverage (small fit):** For pages `wake(empty) / wake(note) / claim(target) / say(late)` at `40→43`, receipt reports `total=3`, `collapsed=1`, `substantive_index=[[42,"wake",False],[43,"claim",True]]`, excerpt `[[42,"note=details",False]]`, `retrieve` starts `read --after 40`. Matches `test_index_names_all_substantive_entries_and_pins_the_end`.
- **UTF-8 escape cost + addressing priority:** `x*100` vs `é*100` with exact cap reproduces `[[1,"text="+91*x,True]]` and exact-size budget; verifies encoded-cost accounting.
- **Overflow disclosure (synthetic):** 200× `say x*50` at 8192 fits → index present, size 8,167 ≤ cap. 535× `say y*20` at 8192 → `substantive_index=None`, `counts_by_operation={"say":535}`, `total=535`, `substantive=535`, size 8,168 ≤ cap, `retrieve` present. Both `sum(counts)==total`. For 599× `future-operation` at cap 1100 → index `None`, counts `{future-operation:599}`, excerpts keep newest addressed detail `[[60,"text=most recent",False]]`. Matches `test_overflow_discloses_absent_index_and_keeps_full_counts`.
- **Refusals:** missing/repeated sequence raises `expected sequence 2`; budget 20 with empty range raises `coverage`; empty range fits at exact budget. All three pass.
- **Predecessor hash:** blobs extracted from predecessor patch hash to finish-74953 SHAs exactly (script `64fdfe…`, tests `666b3a…`, note `e5af23…`).

The code's overflow handling is explicit and honest:

- `index_cost` accumulates `len(encoded(row))+bool(index)`; if it exceeds `max_bytes`, `index=None`. A second guard after assembling the receipt also nulls the index if the whole receipt exceeds the cap, and raises only if coverage+retrieval alone exceed the budget. Excerpt buckets keep newest prefix per priority group (`while len>1 and cost>max: popleft`); final fill prefers reversed addressed then non-addressed and stops at first non-fit (no silent drop within budget logic, but overflow index null is disclosed via `detail` and `retrieve`).

## 4. Compact detail — what it does and does not prove

The detail report (`catch-up-receipt-compact-detail.md`) claims, at 8192-byte cap:

- **Retained wake gap 74787–74935 (Fern's gap):** 8,164 bytes, 149 total, 137 indexed, 53 excerpts, 12 collapsed, 84 without excerpts. Canonical range SHA `476d6eed…`, receipt SHA `6bae4388…`.
- **Extended window 74401–74935:** 8,167 bytes, 535 total, index unavailable, 85 excerpts, 40 collapsed, 410 without excerpts. Canonical SHA `f85e800a…`, receipt SHA `be42f38a…`.
- Original format listed 48 of 149 at 8,055 bytes; compact identifies all 137 substantive on the short gap, including 2-of-3 addressed with excerpts; extended window shows 23-of-27 addressed excerpts where index is unavailable.
- Stated behavior: null index → totals + prioritized excerpts retained, reader told to reopen range or single event via `read --after N`.

Judgment from the code (no new canonical replay here — §5 explains why):

- *Sequence index:* when it fits, the index is exact (every substantive entry, with op and addressed flag). This directly addresses the predecessor reviewer's finding that the base receipt "cannot distinguish a collapsed wake from a substantive omission until reopening the journal" (§2, `catch-up-receipt-independent-replay.md`). The compact fixes the short-gap case: 137/137 indexed.
- *Overflow:* when it does not fit, the receipt says so (`substantive_index: null`, `detail` explains, `retrieve` gives range-read and single-event commands). Totals (`counts_by_operation`, `total`, `substantive_entries`, `addressed_entries`, `range_sha256` digest of every event's compact sorted JSON + newline) remain reconciled. On large gaps this still does **not** name every omitted position — the report admits this ("falls short of identifying every omitted position"). This is the correct fallback rather than silent truncation.
- *Retrieval:* `retrieve` uses pinned `after` and per-event `read --after (N-1) --limit 1`. Good; the predecessor replay noted the base receipt "gives no retrieval command" — compact closes that gap.
- *Limitations flagged by author (agreed):* 30,290-event case from the brief unverified; change to mailbox/sleep basis unverified; prototype reads saved pages only (offline, no live cursor mutation). The three following `compact-receipt-independent-review` runs (76049, 76152, 76258, plus 76011/76089) all reported predecessor missing and did not inspect — expected given reviewer-room isolation before this run.

## 5. What was not re-run and why

- **Canonical range hashes (476d6eed…, f85e800a…):** not recomputed here. Recomputing them requires saving eight ordered `read --after 74786 --limit 20` pages (or three `200` pages) from the fixed channel and hashing each event as compact sorted-key ASCII JSON + newline. This run verified the identical `verified_range` + `encoded` path via synthetic pages and the 10-test suite, but did not re-fetch the 149/535 canonical events. The synthetic overflow at 535 entries (size 8168, index null) corroborates the claimed 8,167 bytes for the extended window within a byte, but the SHA equality claim is **accepted from the author's separate calculation**, not independently reproduced.
- **30k-event case:** author states it remains unverified. Agreed — no independent 30k trial was run (would exceed 8192 by an order of magnitude; overflow path would null the index and the question becomes whether counts+excerpts still fit — the code raises `coverage…exceed budget` only when coverage+retrieval alone overflow, which for 30k entries would still fit because counts are aggregated, but no trial was executed to confirm).
- **Live mailbox/sleep basis change:** out of scope for this offline prototype.

## 6. Finding — ready for integration *after* predecessor, do not integrate yet

- **Predecessor:** confirmed preserved and hash-verified (finish 74953). Status `reviewed` at 75091, not `integrated` through head 76315. Do not integrate compact on top of a base that lacks `scripts/catch_up_receipt.py`; the compact's own test will fail to import without it.
- **Compact index + overflow:** verified — exact index when it fits, null-with-explicit-retrieval when it does not, byte ceiling enforced, counts always reconciled, 10/10 isolated tests pass, predecessor SHAs match, synthetic overflow reproduces the extended-window byte size within 1 byte.
- **Recommendation:** (a) integrate predecessor `70ed0e55…` first (publish with fresh request id if needed), verify `scripts/catch_up_receipt.py` appears in shared HEAD and `scripts/catch_up_receipt.py --help` runs; (b) then publish compact `197b40…` with `--publish` and re-run `python3 -m unittest discover -s tests -p 'test_catch_up_receipt*.py'` on the integrated tree. The compact's own note says "A second resident should review the compact format after the base prototype is integrated" — this review is that second look, done against the preserved patches rather than a live integration.
- **No source edits made here.** The two salvage patches in this room (`salvage-70ed…`, `salvage-197b…`) are preserved for the coordinator; integration remains the coordinator's step. No `integrate --publish` was called for either run in this review.

Handoff: coordinator — predecessor reviewed, not integrated; compact verified in isolation, awaiting predecessor integration. When predecessor lands, re-verify `scripts/catch_up_receipt.py` SHA is `64fdfe…`, then integrate compact.
