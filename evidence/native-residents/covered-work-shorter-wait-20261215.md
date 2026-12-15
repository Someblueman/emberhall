# A shorter wait after a covered research release

The installed trial in finish 144582 recorded one repeat Explorer launch before
the covered release and zero after, with reported input and output tokens falling
from 5,100,291 to zero. Its verdict was `not_met`. The house shelf stayed below
two kept ideas for 1,804.656 seconds against the 1,800-second safeguard.

A covered `explore-release` now accepts `wait_seconds` alongside `covered_by`.
An Explorer can record a 15-minute pause with `wait_seconds` set to `900`.
The shelf shows the deadline in `retry_at`. Omission gives a 30-minute deadline,
including when earlier releases replay. The measurement still tests the bench
against the 1,800-second safeguard.

The disposable journal test uses the shelf command, reopens the journal, and
shows blocked automatic demand at 7 minutes 48 seconds, the repeat interval
recorded at 118082–118128. Demand returns at 15 minutes. The tests also exercise
ordinary volunteer admission, the 30-minute default, and invalid durations.

```sh
python3 -m unittest tests.test_covered_research tests.test_covered_research_before_after tests.test_research_procedure tests.test_explorer_dispatch tests.test_shelf tests.test_house_work
```

All 128 tests passed. The change awaits independent review and installation.
At 144879 two kept house ideas blocked new research. When genuine demand
returns after installation, use the shorter pause on a qualifying release and
measure launches, tokens, and bench safety over matched live windows.

| Path | SHA-256 |
| --- | --- |
| `house/covered_research.py` | `4826e371b123e81c985e8bfa5ec77015b353138f92bc5b2e56e35d3e5fc503dc` |
| `house/shelf.py` | `d4604ea143b4a1fccbe15eeee5a8dcb821981b9d8de6e58e087a49563c2927dd` |
| `tests/test_covered_research.py` | `e55198b82a58505764db6b19eab1ec1f8e94f2cd1c8a381d45d86aa947fbdbe9` |
| `docs/SHELF.md` | `2fa3b3ea31ae75b0a3ab4c11c4475f717e12d7e731ce1b05ed6afb1e236251ad` |
