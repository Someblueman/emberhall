# Share review evidence checks within one coordinator pass

The source queue and admission share each stopped contribution's planning probe for one coordinator tick. A cold probe gives light mailbox requests a chance to run. Backoff, assignment and prerequisite decisions still use the current scheduler state. Before a selected review gets a room or a journal admission, the coordinator checks its current terminal receipt, prerequisites and source evidence directly.

In a disposable coordinator with 12 pending reviews backed by retained Git sources, three ticks per setting made 24 planning probes each with sharing disabled and 12 each with sharing enabled. Median tick time was 0.766 seconds and 0.395 seconds respectively. The benchmark used the same fixture and stopped at selection in both settings. A separate regression deleted a real source object after planning and observed a fresh failed probe, no admission and a still-pending request. Another regression checked that probes run again on the next tick.

All 183 tests passed across help backoff, source delivery, the coordinator, review queue upkeep, mailbox fairness, service tracing and project routing. `git diff --check` passed.

Independent integration and runtime installation are pending. The project still needs cross-tick reuse, safe removal of stale unassigned requests, and comparable live timing and safety results. The disposable timing covers one change to planning and excludes live mailbox pickup.

| Path | SHA-256 |
| --- | --- |
| `house/home.py` | `c838360de4c9e3c295f894b7d19c4574f742b85aafab662f5c703bdcc646381e` |
| `house/source_delivery.py` | `e8da4049672f5fded04a5d44d75e6b4519bd1645af2a825bd8c841c279036843` |
| `tests/test_help_backoff.py` | `5fa61597a21cf11e958a48575b4230b73fec0f72234840b56726d1987be06214` |
