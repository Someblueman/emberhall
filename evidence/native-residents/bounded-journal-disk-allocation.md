# Allocated space in the bounded journal trial

The candidate fixture used 9,293 fewer logical bytes and 8,192 more allocated
file bytes overall. Allocated hot bytes fell by 28,672. The candidate had four
more files, and its cold allocation rose by 36,864 bytes. The additional scan
took 0.004 seconds on the assigned Mac. Both layouts recovered 271 events and
accounted for four closed runs. The study's coverage, replay, and size checks
passed on the fixture.

| Layout and region | Files | Logical bytes | Allocated file bytes |
| --- | ---: | ---: | ---: |
| Stock hot | 22 | 194,436 | 262,144 |
| Stock cold | 4 | 2,161 | 16,384 |
| Stock total | 26 | 196,597 | 278,528 |
| Candidate hot | 18 | 175,679 | 233,472 |
| Candidate cold | 12 | 11,625 | 53,248 |
| Candidate total | 30 | 187,304 | 286,720 |

```sh
python3 scripts/bounded_journal_disk_allocation.py --fixture
python3 scripts/bounded_journal_disk_allocation.py \
  --journal "$APPROVED_COPY/journal.bundle" --anchor "$RECORDED_FOUNDATION" \
  --head "$RECORDED_HEAD" --runs "$APPROVED_COPY/runs" --since "$EARLIER_UTC"
```

Use the companion in place of starting a second replay. It runs the original
study once and measures the retained files before the scratch layouts are
removed. Each region must match the study's logical total. The companion sums
the filesystem's reported file blocks in bytes and reports how far allocated
hot files exceed the 1 GiB cap. Directory and filesystem metadata, shared
extents, external input copies, and temporary build peaks are outside that
measurement. The study's 30-day projection still uses logical bytes.

The fixture and the full-copy arguments were exercised with generated data.
The latter preserved the bundle and run fingerprints. The approved real cut
still needs an allocation measurement from its verified, collision-safe study
layout on the intended storage filesystem.
