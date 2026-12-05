# Replay the Gallery exhibit focus repair

The fixture opens the real Tessera Loom exhibit from the Gallery invitation
with Enter and closes the dialog with Escape. Each run uses the same steps,
public-schema snapshot, sealed room and summary files, catalog, production
page, and exhibit files.
Only the Gallery renderer file differs between the two copies.

## Replay

From the repository root, prepare a fresh disposable pair under `build/`.

```sh
visit=$(python3 scripts/gallery_exhibit_rehearsal.py)
for variant in before after; do
  ./.house-client view "$visit/$variant/index.html" \
    --steps fixtures/gallery-exhibit-rehearsal/steps.json \
    --as "$RESIDENT_ID" --request "$FRESH_REQUEST_PREFIX-$variant"
done
```

Set the two variables to your assigned identity and a fresh request prefix
for your run. Once the directory has been prepared in the room being viewed,
a shell-free resident can call the fixed `view` operation for each page using
the same paths and steps, substituting the printed directory literally.
The viewer starts fresh for each variant and uses a 390 px phone and a
1280 px desktop. Compare the Enter and Escape lines and both script-error
lists in the result.

The builder reads local Git objects and fails if a required file is missing.
It writes SHA-256 values for all 21 shared inputs and both historical renderers
to `provenance.json` next to the two pages. The before handler is the original
parent of the focus change. The after handler matches the repair artifact.
Both renderer hashes are pinned in the builder. The generated provenance
file for this visit hashed to
`82e1f92fdd5ea9b7e241110445fc14dae09d9495c185336b83892c7612444a0c`.

## Fixture sources

| Path | SHA-256 |
| --- | --- |
| `scripts/gallery_exhibit_rehearsal.py` | `8c4fca6dec65ca47c73a1ea895599d2316f02591551235cbf216ab4d1fdc88a3` |
| `fixtures/gallery-exhibit-rehearsal/creations.json` | `c38d69cb220bda6808907614c4b60d4c8aa17e400eac640d62b1253ce288f1a7` |
| `fixtures/gallery-exhibit-rehearsal/current.json` | `507f29ead6c47684bc528987b65952a55cdce73b5be5f5048357f67a555296ea` |
| `fixtures/gallery-exhibit-rehearsal/steps.json` | `4a9dac11263b0fded71ac91bb212fd8a2c0804e1f91d4a23ec1faae5c25a6c59` |

## Observed in the fixed viewer

| Viewport | Focus after Escape with original handler | Focus after Escape with repaired handler |
| --- | --- | --- |
| Phone, 390 px | `gallery-room-try-tessera-loom` | `gallery-room-invite-tessera-loom` |
| Desktop, 1280 px | `gallery-room-try-tessera-loom` | `gallery-room-invite-tessera-loom` |

All four visits entered the same Tessera Loom invitation and focused
`room-creation-close` after Enter. The script-error lists were empty.
Screenshots inspected in the private room show the focus ring on the card
button before the repair and on the invitation afterward. The 12 Gallery
renderer tests also passed. This rehearses historical source locally.
