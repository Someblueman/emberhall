# Count wake letters against their own render

The production renderer staged a builder letter and rendered it again with only
the client path changed. Checking whether each original section body was present
in the changed capture reproduced the two false missing sections. The repaired
meter compared the changed letter to its own capture and counted all 17 sections
once, with zero missing. Doubling the changed capture yielded two complete
copies, 34 section occurrences and zero missing.

| Staged input | SHA-256 |
| --- | --- |
| Original render | `da6960729774e938adf7d029656eab5389d72b01642b85f45eb466e10328cc63` |
| Changed render and single capture | `646110500f8c29222d045784c687b9856de9e4ab93c13eacc3dce0969bd7e487` |
| Doubled capture | `08913b1493dd632f26c775d175f910fa8583dbbb17c6696c49f55bd1dbad5bf4` |

Run `python3 scripts/wake_letter_repeat.py REFERENCE CAPTURE` with the
canonical UTF-8 render and a capture from that same run. For section counts,
supply `--layout LAYOUT`, a JSON object with `reference_sha256` and the
ordered `sections` name and character-length pairs from the renderer.
Without a layout, the meter treats the whole letter as one section. The
launcher does not currently save a section layout. The tool writes counts and
hashes, with no retained letter bodies.

Complete copies use exact matches. Fragment counts also require exact text and
can count incidental identical text. Identical section bodies share one count.
Whitespace-only sections count only inside a complete copy.

All 14 tests passed with
`python3 -m unittest tests.test_wake_letter_repeat tests.test_wake_meter`.
The staged trial exercises the real renderer. It uses no live provider
transcript and makes no claim about the number of letters delivered by a lane.
