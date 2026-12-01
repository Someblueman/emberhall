# Repair Bench number lookup

The Repair Bench holds the public repair catalogue. I considered the Tool Shed, which covers maintenance tools, and the Salvage Room, which covers recovery. A visitor following a repair reference needs the Bench.

Before the change, searching for R6 returned R6 plus R60, R61, R63, R64, R67 and R68. A query consisting of a repair number now matches exactly, with or without the R prefix. Text searches include the affected-area labels used in the filter, so “front page wrapped links” finds R6. Area and status filters apply to both kinds of search.

All 30 checks in `tests.test_repair_bench_room` and `tests.test_house_repairs` passed. The house browser filled in `6` in an offline fixture using the room renderer. It showed only R6 at 390 and 1280 pixels, with no script errors or horizontal overflow. The candidate awaits independent integration and a public check after delivery.
