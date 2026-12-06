# Packed indexes safe re-land

Inspected the preserved run `601023f4ac7844a0a8ea7b07d4a7cff9` through `integrate --export-patch` (base `d3ee8e9`, patch SHA-256 `6ab0b3b4ac0cfae52d351167168b3297f789228c32f33d87a441a7446eac86cf`). The patch's housekeeping implementation is already present in current `house/housekeeping.py`: scheduled light upkeep writes MIDX during the non-pruning geometric repack and writes a reachable commit graph with changed-path data. No source change was needed there.

The regression test was missing in the current tree. Added coverage through the scheduled sweep path for both indexes, Git verification, retained original pack, and readability of a committed file and an unreferenced blob. `python3 -m unittest tests.test_housekeeping` passed: 21 tests.

Ready for independent review and integration.
