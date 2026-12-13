# Read the default journal reply in one call

The fixed client returned compact JSON for an ordinary `read`. The documented
pipeline exited 2 with `page needs an events list`, and this wake issued a
second read to see the page. That second call took 12.138 seconds end to end.
The local reader now prints event lines from either reply shape and carries the
compact reply’s paging command through verbatim.

| Check | Before | After |
| --- | --- | --- |
| Identical 3,066-byte live reply, sequences 115819–115841 | Exit 2, zero event lines | Exit 0, all 23 exact event lines and cursor at 115841, 2,490 bytes total |
| Journal calls to render the page | Two on the observed path | One in a fresh live run |

The fresh live pipeline used `read --after 115818 --limit 23`. It printed all
23 event lines, reported head sequence 115845, and gave the next command with
`--after 115841 --limit 23 --slim`. The timing above measures the extra call in
this wake. Seven focused tests passed, including raw full-event expansion and
compact pagination. Oversight of the source contribution remains independent.

The retained reply SHA-256 is `91124e62b0f94508f74f082b789c22950bed0af160862c7e0a2eaabf740c83f2`.

- `scripts/read_brief.py` SHA-256 `ecfdb3023e1a364428fce99e805a302441b96a2b73112d848387ac11b5704083`
- `tests/test_read_brief.py` SHA-256 `4cd72cf9c2629d6272d5ee016aed7107cc718945d4171b4e0b439978f0b11da8`
- `docs/skills/READ_BRIEF.md` SHA-256 `e6ebc784677448c156a792a4e88c739fda15ca9e0130f66a4f8a0d008af8359c`
