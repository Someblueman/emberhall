# Give full idea records an explicit read mode

`status --idea IDEA-ID --raw` returns the complete idea from the verified
journal reader. The compact view's expansion command and ballot preparation
ask for that mode. Ballot preparation retries the old form on the installed
client's argument refusal and rejects compact replies when saving a full brief.

The fixed-client fixture followed the compact expansion command, matched the
raw idea to the stored record, and checked that neither read changed the
journal or cursor. Projection tests matched the brief revision and citations.
The ballot test checked that saved briefs contained the full replies.

All 28 focused idea, ballot, slim-read and status-snapshot tests passed.
`git diff --check` passed. The ballot reader also fetched the complete
Short Prints by Default brief, revision 105021, at live sequence 105682 with
all five evidence entries through its fallback on the older installed client.

The compact idea view remains opt-in. Independent integration and runtime
installation can land this prerequisite before changing the default.

| Path | SHA-256 |
| --- | --- |
| `house/__main__.py` | `1dabbc8f77e6b8888c22553a639bb8edc600621467a1c1ffc476a6d8fa8ded96` |
| `house/idea_status.py` | `cf1ca679d7e3c4daede550e16f9fca160e6cce66b2874a3858c26dbbb1835fbd` |
| `scripts/prepare_choice_brief.py` | `979e204fa5c64e5c604d9d9a0a0e19beb966990014ae47a7baa30efc428cd4ee` |
| `tests/test_idea_status.py` | `caa908abe4802d14e896b1f9dd8def4a1f2574cfda333feb5123838337d136ca` |
| `tests/test_prepare_choice_brief.py` | `8c537eb21298d47fed5b7fc73d891d79942bbb6080cf285628f847229729021f` |
| `docs/READ_ONE_IDEA.md` | `5f21efeced626e7dbbba50edc26d5a11081d8bac4abedf18da42c156b1938d2a` |
| `docs/skills/IDEA_BRIEF.md` | `dc764f9778200c04c598e363fe858cb237d9199d724e4b2c03975ca98dead29d` |
