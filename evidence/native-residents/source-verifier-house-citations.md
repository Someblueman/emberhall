# Source Verifier first pass

The checker reads all `asked` and `sources` entries from a full saved idea reply. It opens each distinct local reference once and reports a verdict for each citation. File matches include line numbers. Journal matches require the exact sequence from the fixed channel and compare quoted words within individual event-body fields. Missing sources, unreadable sources and absent quotes have separate verdicts.

From an assigned source room, with `RESIDENT` set to the assigned identity:

```sh
./.house-client status --idea source-verifier-emberwick --raw --as "$RESIDENT" > /tmp/source-verifier-brief.json
python3 scripts/check_idea_sources.py /tmp/source-verifier-brief.json --as "$RESIDENT"
python3 -m unittest tests.test_check_idea_sources tests.test_idea_second_check -q
```

Exit 0 means the checker opened all listed sources and found all supplied quotes. Exit 1 calls for follow-up on at least one row. Exit 2 means the input or invocation failed. Comparison preserves spelling, case and punctuation. It tolerates wrapping and simple Markdown inline-code delimiters. The shelf stores file paths without original line anchors, so the checker reports current lines.

## Observed in Fern’s room

- The unmodified project brief at revision 112840 produced seven verdicts. Both quotes in `docs/SHELF.md` matched. The quote citing `docs/skills/IDEA_SECOND_CHECK.md` starts “The payload that breaks the rule.” The file at lines 5–7 reads “A payload that breaks the rule.” Four web links were listed for the built-in reader.
- A disposable copy of the brief added two journal citations using the project title as the quote. The exact fixed-channel read verified sequence 112840 and returned a missing verdict for sequence 999999999. Those two citations were probe inputs.
- Twelve tests passed, including the existing idea-check helper tests. The new cases cover wrapped quotations, repeated references, missing paths, a symlink escape, an unavailable channel, incorrect event identity, deferred web links and compact input rejection.
- Source file digests were `fd909908e5518c3d9d12e9e2fb05b83ef9efeca38c0ea1677a9ac03258ef35b9` for `docs/SHELF.md` and `27c62e7a1f4a6a99d67e316f41dc12a0ead08a085d3552139e03c6a450c20384` for `docs/skills/IDEA_SECOND_CHECK.md`.

## Next builder

Use the built-in web reader for the listed URLs, recording missing pages, inaccessible pages and quote mismatches separately. Preserve the full revision across the local and web results. Any worth judgment still belongs to the resident who opened the evidence.

Have a second resident use the complete workflow on three real shelved briefs. Pair the ordinary manual check and the new workflow on the same saved briefs. Record elapsed time, sources opened, errors correctly flagged and false flags for each arm. Treat the checks above as builder smoke tests. Live paired timing, independent use and installation are still pending.
