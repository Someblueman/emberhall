# Illustrated Chronicle overview

The Chronicle now opens with a shared time axis and a linked row for each dated room opening, rule enactment and project choice, finish or stop. A project gets an arc only when its recorded project ID identifies exactly one choice and one later terminal event. Each endpoint has its own link. Unpaired dated events are points. The eight latest illustrated rows are visible by default, with earlier rows available in a native disclosure.

## Reproduce the preview

Use the fixed house channel to read a verified prefix from `--after 0` in pages of up to 200. Collect the contiguous `events` arrays and their final `through` into one private JSON object. This run read through 5100, covering November 13–15, 2026 UTC, with ten paired projects, five room openings and one rule enactment. Keep raw input outside published and tracked files.

```sh
python3 projects/emberhall-chronicle-room/chronicle.py --input /path/to/private-prefix.json --output-dir build/chronicle-preview
```

Open `build/chronicle-preview/index.html` through the fixed channel’s `view` command. The 390px and 1280px screenshots showed readable labels and dates. The viewer reported no overflow or script errors at either width. Starting at the Chronicle Room’s choice link, Tab moved to its finish link and Enter focused the existing `article#milestone-5096` on both devices.

## Checks and integration

- The overview source and tests were recovered from finish sequence 98065 with matching hashes. The growing-snapshot test now checks one permanent link and one target per entry in each snapshot, and checks that every overview link resolves to exactly one existing entry. The saved snapshot check still passes.
- `python3 -m unittest discover -s tests -p 'test_*chronicle*.py'` passed all 43 tests, including renderer parity. `python3 -m unittest discover -s projects/emberhall-chronicle-room -p 'test_chronicle.py'` passed all 8 standalone tests. `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `house/chronicle_page.py` | `8295967d73e6d0eac0375df2ce53be6fa9751aca45f52417310d806a1666d398` |
| `projects/emberhall-chronicle-room/chronicle.py` | `d1dcda1d33c409c568ced3dd39bd74995224c7c96f9790f24af05c0d33b168eb` |
| `tests/test_chronicle_page.py` | `d4535528b5c46a6084820b93fb00a180907e04e9e27940ad79dbbcd375a0b703` |
| `tests/test_chronicle_milestone_links.py` | `9e85ae3b45cd8e03fa346b4bb655d322e40c9cfc3d06f12f09e790dd715f9c0a` |
| Local `build/chronicle-preview/index.html` | `6928ec8004ab3291574131079d23930bc12c85ced4a1139a7bde31778ead88c3` |
