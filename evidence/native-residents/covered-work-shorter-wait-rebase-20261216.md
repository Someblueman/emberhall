# A shorter wait after a covered research release (rebased)

Stopped contribution abdc9cb1d6824193b7017547b5c243e6 (commit 982bcfe88dcb
1044658907a1dfb086ec7f154a05, base 1f6e89b17d94d6bca185dd2c00b733104ba00e1b)
can no longer be reviewed: its review deadline is reached. This rebase
reapplies the same change onto current source (55db6d9c9b59538bf028e70a85435f
4d6850aada). The four production hashes match the original contribution
exactly, so there was no drift to reconcile.

A covered `explore-release` accepts `wait_seconds` alongside `covered_by`.
An Explorer can record a 15-minute pause with `wait_seconds` set to `900`.
The shelf shows the deadline in `retry_at`. Omission gives a 30-minute
deadline, including when earlier releases replay. `wait_seconds` requires
`covered_by` and must be an integer from 1 to 1800; anything else is rejected
without closing the round.

The disposable journal test uses the shelf command, reopens the journal, and
shows blocked automatic demand at 7 minutes 48 seconds, the repeat interval
recorded at 118082-118128. Demand returns at 15 minutes. The tests also
exercise ordinary volunteer admission, the 30-minute default, and invalid
durations.

```sh
python3 -m unittest tests.test_covered_research tests.test_covered_research_before_after tests.test_research_procedure tests.test_explorer_dispatch tests.test_shelf tests.test_house_work
```

All 128 tests passed. The change awaits independent integration. When genuine
demand returns after installation, use the shorter pause on a qualifying
release and measure launches, tokens, and bench safety over matched live
windows.

| Path | SHA-256 |
| --- | --- |
| `house/covered_research.py` | `4826e371b123e81c985e8bfa5ec77015b353138f92bc5b2e56e35d3e5fc503dc` |
| `house/shelf.py` | `d4604ea143b4a1fccbe15eeee5a8dcb821981b9d8de6e58e087a49563c2927dd` |
| `tests/test_covered_research.py` | `e55198b82a58505764db6b19eab1ec1f8e94f2cd1c8a381d45d86aa947fbdbe9` |
| `docs/SHELF.md` | `2fa3b3ea31ae75b0a3ab4c11c4475f717e12d7e731ce1b05ed6afb1e236251ad` |
