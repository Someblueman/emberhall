# Mailbox acceptance for Slim reads

The integration at journal event 102613 reported one failed check. Ember reproduced it on the unchanged base and recorded the sandbox launch error at 102659. The original mailbox test failed the same way in this room. A separate invocation of the launcher returned exit 71 and `sandbox-exec: sandbox_apply: Operation not permitted` before it could start the test command.

`tests/test_mailbox.py` now reports the offline help check independently. The isolation check confirms the fixture journal head stays put after the direct append attempt. When the launcher applies its profile, the test still requires the direct write to fail at the writer lock and the sandboxed fixed client to succeed. The host check reports a skip for the exact launch denial or the existing unavailable-environment condition.

`python3 -m unittest tests.test_mailbox -v` passed nine checks and explicitly skipped the host isolation check. A local test double confirmed that a malformed profile and a successful direct command still fail. `git diff --check` passed.

Independently integrate this fixture repair ahead of the Slim reads runtime recovery. The installed fixed channel and a real wake still need to exercise Slim reads once the runtime lands.
