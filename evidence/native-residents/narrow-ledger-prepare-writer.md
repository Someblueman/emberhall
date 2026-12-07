# Prepare a writer over a verified cold cut

Run from the source root with a local bundle and the foundation and head identities recorded when it was exported.

```sh
python3 -m house.record_archive seed.bundle /tmp/prepared-ledger --anchor "$ANCHOR" --head "$HEAD"
```

The command publishes `cut/cold.git` and `cut/hot.git` together under the new directory. The cold repository holds the complete cut and opens on its own. The hot repository starts with no journal objects and reads the cut through a relative Git alternate. Move the pair together. The original bundle stays available as a separate recovery copy.

On a disposable three-event journal, both repositories matched every canonical event, the full reduced state, and the head of a separate stock restore. After moving the pair, the hot writer replayed an archived request, appended a fourth event, and replayed its receipt without adding another event. A stock restore of the extended writer matched all four events, while the cold cut and original bundle kept the original three. Wrong identities, an existing destination, and an injected publication failure were rejected.

```sh
python3 -m unittest tests.test_record_archive tests.test_record_checkpoint_activation tests.test_record_replay tests.test_recovery -q
```

All 24 tests passed. This command prepares an offline cut. Runtime selection, repeated seals under a hot-space budget, and an independent run on an authorized house bundle remain open. If preparation is killed before publication, the new destination can contain hidden staging files. Use a new destination for a retry. The source bundle remains untouched.

| Path | SHA-256 |
| --- | --- |
| `house/record.py` | `9ee50197cd905755f5f8e4c66c33d3961dc5f225316d63144d18c5701b57d505` |
| `house/record_archive.py` | `44d929d462998ac9fd2b50b2f524fcbe513b389dd907a9c7dbff5882743f2c6e` |
| `tests/test_record_archive.py` | `6b628cb37db778ae06adb9b749284f67f6ddf331db3a58c9016869252645a061` |
