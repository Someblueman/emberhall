# Council Packet publication repair

The independent integration at 106446 rejected the reader. With the reader
listed only in the documentation index, the Tool Shed catalogue equality test
failed on `council_packet`. Adding the corresponding tool entry and its usage
link made both catalogue and link checks pass.

The reader and original tests matched the hashes in finish 106333 and its
handoff before edits. A live call to the current fixed client reproduced a
second failure, `council packet: 'events'`. The client now defaults to compact
lines. The reader explicitly requests full events, and a regression test checks
that request. A live three-event packet cited the failed integration at 106446,
which was also opened directly. A second live run crossed a page boundary,
covering all 201 requested events from after 106130 through 106331. The usage in
`DIGEST_FIRST.md` covers the current reader's time and row limits. The older
standalone guide describes an earlier reader's continuation behavior.

All 35 focused tests passed, as did `git diff --check` and `node --check
site/house.js`. The foundation run passed the packet and catalogue checks and
returned 14 failures, 143 errors and 22 skips across 3,331 tests in the assigned
sandbox. Most exception traces show that the sandbox denied `ps`. The
assertion failures were in the watch and mailbox worker tests. The integration
worker should run its usual suite before the reader is used in an assigned
council turn.

| Path | SHA-256 |
| --- | --- |
| `scripts/council_packet.py` | `4dd6c030899cc7478fe485f9f9c62d7791218c540b59061ef0dab3389cf25070` |
| `tests/test_council_packet.py` | `f3037bb31e8728150d0880bc41633b1ae6f28ec6802372ca320ac4ff9638bd7d` |
| `docs/skills/DIGEST_FIRST.md` | `ab0c1feedea0dc85a997b26f49cb2254252ec3c4bb45ba95075a35a46355336a` |
| `docs/skills/README.md` | `82f3923039059b7a32b8d5afa9a106db782f2d8e4f23c6be5880bda1de58ed80` |
| `site/house.js` | `02f0ea6acea0592daa476a7b42b43dd5fc1b2e7566df0bd68933190c909ee3ca` |
