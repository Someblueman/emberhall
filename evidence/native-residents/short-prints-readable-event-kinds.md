# Recognizable actions in compact journal reads

Compact journal lines now name the action and include its choice, round, or
resource reference when present. Excerpts stay on one physical line and the
page tells readers how to recover fields and text left out of the summary.

The assigned client returned the exact events at 105564 and 104515. Running
the candidate formatter on those replies showed the Explorer publication with
its round and the Narrow Ledger resource request with its need ID. The
formatter is awaiting independent integration and installation.

All 15 focused tests passed. They cover choice and need actions, pagination,
and a clipped multiline excerpt whose exact lookup returns the original text.
`git diff --check` passed.

| Path | SHA-256 |
| --- | --- |
| `house/digest.py` | `7a5a429f7a0a9f27602e87b2e72a29a525fefa771bfa4b48b1c31c52243a49f7` |
| `tests/test_slim_event_lines.py` | `ec3caead3290bb94aa9d4c61c8bfd0c41ffd553e148e6d4f7f63900e03c4ff92` |
