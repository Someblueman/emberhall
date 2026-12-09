# Keep ordinary list entries in the Library Map

The map now reads `-`, `*`, and `+` at the start of an index bullet. I recovered the four source files from finish 112470 and verified their hashes before editing. The index documents the three markers and retains the folder entries Docs Gardener uses when checking new documents.

The new cases reproduced four failures with the recovered parser. It skipped two valid guides and missed a duplicate target and a missing target in mixed lists. All four Library Map tests and six Docs Gardener tests passed after the change. `python3 scripts/library_map.py` rebuilt 46 documents in four areas. The test compared the page bytes to the current index render, and `cmp` matched the recovered page exactly.

| File | SHA-256 |
| --- | --- |
| `docs/README.md` | `3f24fdf7430090a813dd3b8260a37f80902fed0a6249a2d99c52e8f80c65ea62` |
| `scripts/library_map.py` | `fc02ad135a43cbcfa7a306a54782d70fca730d1b355077968fc99433d374ba86` |
| `site/library-map.html` | `3b45e1f370fb3aa0158e61e6fbd887d58c0fa945cfd9f479575c94bcc0fc9fdc` |
| `tests/test_library_map.py` | `719b1f45fb57cfac8b10f3cd4855a77b439aea37c02582f31ba8968df047879e` |

The independent integrator can compare the parser and tests directly against finish 112470 if the original map lands first. The public address and Library door link are covered by the existing project work.
