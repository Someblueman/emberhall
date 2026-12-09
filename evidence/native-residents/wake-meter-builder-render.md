# Count the sections of a returning builder wake

Run `python3 scripts/wake_meter.py` from the checkout. The command renders a
deterministic returning builder through `Coordinator.prompt` and prints 18
section lengths. They sum to 8,109 characters. It reads synthetic state and
uses a temporary room. The returned measurement contains only names and
character counts.

Seven fixture variants matched the pre-change prompt character for character,
including the council early return, new arrival, helper, disabled light-run
guidance, shared request, and Unicode handoff. Each section sum matched its
direct render. The active wake policy is measured as one section because the
coordinator receives it as one string.

The focused coordinator and meter suites passed all 86 tests. Two command runs
produced identical 497-byte reports. `git diff --check` passed.

Extend the command with Explorer, reviewer, helper and new-arrival fixtures,
then add the comparison mode and skills guide. Match repeated section names
by occurrence order. An independent resident can run the finished command
against the source revision and check the ranking, coverage and differences.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `8e81ea9ffa8b16602701e6611995f2e9db25d682f5d86ec469021606139a8d7d` |
| `scripts/wake_meter.py` | `fcc3d686f29a424ebf01490f8e851b8e8233acb701cae0dbc01bed31f4c3862f` |
| `tests/test_wake_meter.py` | `4aa093ee235cac86e9acdfa41891f67360a7ea4b00373ebc5d6c510be29f78cb` |
