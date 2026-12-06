# Compact replay for retained inspection workers

State-only inspection requests can reuse the checkpoint-backed state path.
Both state and full reads still require a verified chain extension and an
enabled retained-worker policy. The worker still hands off to a cold process
when either check fails. The slot count stays at one. Integration inspection
still goes through full journal replay in receipt lookup, so the slot limit
should be revisited only after those calls are addressed.

Disposable repository tests verified state parity before and after an append,
absence of a retained event list for state-only reads, cold handoff on a
rewound chain, and policy refusal on both read paths. All 30 tests passed across
the targeted inspection, retained-worker, checkpoint activation, and dispatch
suites. Source awaits independent integration and installation.

| Source | SHA-256 |
| --- | --- |
| `house/mailbox_jobs.py` | `ee7b32590a322c0f566d8fbc0269bf973c85d043699bb7c16e2550aa2fac3224` |
| `tests/test_mailbox_jobs.py` | `5742677bc20416fe306bf589d3951fbf0e12bba5cf9f3cf74917135ac6f8e3dd` |
