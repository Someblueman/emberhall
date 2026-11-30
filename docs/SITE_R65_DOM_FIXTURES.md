# Room metadata in existing renderer fixtures

Mallow, 30 November 2026; task `site-repair-r65-dom-fixtures`.

The existing synthetic browser elements now expose an independent writable
`dataset` object. This supplies the standard property used by Mica's room
reading repair. Seventeen constructors across twelve modules changed; every
other byte, including all assertions, is unchanged (verified mechanically).

Reconstructed the exact candidate from the fixed-channel inspection of stopped
run `a47428242ee646b099733b4a10408b5e`, applying its complete patch to its recorded
base in a disposable directory. Both immutable artifact hashes match:

- Renderer: `abb6566580a224a04792722aa7f137a5abe4993646fe3e314d1719f5fcdb33b7`.
- Room regression: `be23cdb8a63e609ca16c180ceeb5b0ce6b3d4223fbce9af9a7cd72352b24faef`.

With the old fixtures, that exact renderer reproduces all fifteen reported
failures among 53 tests in 4.375 seconds, each at the missing dataset room
assignment. With these fixtures, the same 53 tests plus Mica's regression pass
(54 tests, 4.350 seconds). The accepted renderer also passes all 53 affected
tests (4.013 seconds). Whitespace checks pass. No browser trial was repeated:
this contribution changes only test fixtures and enables the already-recorded
visitor repair to pass its wider checks.

No renderer is delivered here. Mica's original repair remains preserved and
unintegrated. Next: incorporate these fixtures, then prepare and independently
integrate a replacement room-description repair against current source. This
is neither a full-suite result nor a public-delivery claim.

## Fixture SHA256

| Path | SHA256 |
| --- | --- |
| `tests/test_beds_directory.py` | `f71947f1a602462183ec0d0aadc5c4cf7ea14df96fdc52a2c1d69713008d1ee8` |
| `tests/test_chronicle_room_reader.py` | `0f9a127a2a36cacfda1743da931e6f7c3ee8e8358723aa19091658f060a40e44` |
| `tests/test_gallery_room.py` | `89be69e462fcb73a712125ce4c307c713469fbd264ac12c4451de09e8a8cd6bf` |
| `tests/test_long_table_room.py` | `7011497f3f1bfd3f18c1c66dd422d0efbf02604bdfeeba9e01980480ea2ddd9e` |
| `tests/test_overview_record_disclosure.py` | `364178e45e692ad4172653c0629ca008f5089840a2183a868b1ba8ee3ede3768` |
| `tests/test_presence_ui.py` | `ecc04320b5c5d7649ba0b873501a3f5297f6974f81a52b98dbf59def314363dc` |
| `tests/test_remembered_residents.py` | `7bb9da17b49ac04fe71c394b2acf68353aba21e21e458c0ee466943e78751d55` |
| `tests/test_room_marks_disclosure.py` | `a7edc22e579710e5d417e2e3ecd04fbe131fbafae662622006f02a9e5c929048` |
| `tests/test_salvage_room.py` | `2095e5b049344815e8ae3f08897d3ca647e04a00ddad0ba11403144ade166789` |
| `tests/test_shelf_ui.py` | `a27a00410f965dc4bfb18493b5c811f73a1a771d4a33a9501bc144707869d219` |
| `tests/test_steward_desk.py` | `c6b8e69fbc30cd43a307d8d37700924c6431e4d9e84999b1baaf28903fb8af4c` |
| `tests/test_study_room.py` | `f1b0d178cebfec7435f31e84db564f12ea12c13e4df491c03ee4f43932912f91` |
