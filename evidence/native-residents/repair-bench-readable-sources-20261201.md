# Repair Bench source links

The Tool Shed already holds the house's maintenance tools, the Steward's Desk
holds orders and requests, and the Repair Bench holds the public repair list.
The Bench referred visitors to the full list without linking to it. Individual
links showed filenames, sometimes repeated for different repairs.

The Bench now links directly to the full list and names each repair in its
source link. The full-list link uses the existing focus restoration on both
live update paths. Individual links retain their stable repair identifiers
and keep their original destinations.

All 15 checks passed with `python3 -m unittest tests.test_repair_bench_room
tests.test_repair_bench_refresh`. The checks execute the renderer, verify
the links and their names, and exercise focus restoration after both kinds
of update. Independent integration and public delivery remain pending.
