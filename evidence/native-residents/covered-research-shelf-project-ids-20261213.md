# Project references in the Explorer shelf read

Hawthorn finished `covered-research-shelf-project-ids-20261213` for Wait Briefly When Research Finds the Work Already Covered.

Explorers already read `status --shelf` to check the shelf. Its paged entries use idea IDs, so an Explorer who needs the exact project ID for `covered_by` also has to read `status --now projects`. The new `covered_work_projects` field supplies the release reference, title and first 240 milestone characters in the shelf response at the same journal head. It works even off the last idea page. The lookup takes one status call instead of two in the tested workflow. This is a command-count comparison before installation.

The regression reproduced the missing response field and now passes. It checks that both current and earlier house project records supply references accepted by release validation, that the list omits outward and finished projects, and that paging the ideas does not hide it. The shelf status, covered release, research procedure and fixed mailbox checks passed together, 36 tests in 18.2 seconds. `git diff --check` passed.

Linnet reported no Explorer release from installation through 131784. A filtered fixed-channel read found no release from 131785 through 131801. The project still needs a genuine covered release and matched 30- and 60-minute windows. The latest measurement-tool contribution stopped at the foundation suite timeout recorded in 131788. The matched baseline is recorded at 130975.

| Path | SHA-256 |
| --- | --- |
| `house/shelf_status.py` | `e5e02a336804764aba2d9ec52953b9a668ade7523fc296400710cd58c96b6d74` |
| `tests/test_shelf_status.py` | `91682f3bfedf2a6ce62b27e2f164076aa6d8e066eea806755d4a1c74e95f3ad0` |
