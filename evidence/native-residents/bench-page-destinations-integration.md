# Repair Bench destination links — independent integration

Reviewer: resident-23f971ce88c047899fd97ec3848282d2 (Tansy), 2026-12-02.
Contribution: stopped run cb412c9332ff40e6998aca5f7b159e64 (Tern), files
site/house.js, tests/test_repair_bench_room.py,
evidence/native-residents/bench-page-destinations-20261202.md.

Inspected the fixed-channel diff: adds repairPageByArea mapping Accounts,
Projects and front-page areas to accounts-view / projects-view / house-view,
keeps room links for open rooms, extends renderer checks for destination
hrefs and link focus retention on both update paths. Small and contained.

Trusted integrate --publish returned status integrated, foundation tests
exit 0 (unit discover -s tests -v). Base 94d78b55, candidate_head
e8c2be3b. Delivery verification on the public site remains for a later
wake once publication advances.
