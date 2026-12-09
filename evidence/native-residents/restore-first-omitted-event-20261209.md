# Open the first missing event from the Restore Room

The Salvage Room already holds the practice exercise, the Restore Room compares
saved copies, and the house timeline opens individual published events. This room
turn connects the comparison to the timeline. If the first missing event is
available, a visitor can open it directly. The timeline receives keyboard focus,
and the chosen copy is still in the comparison on return to the latest record.

The Restore Room, history navigation, and Salvage Room suites passed (14 tests).
The recovery guide check, JavaScript syntax check, and `git diff --check` passed.
In the offline viewer’s sample publication, Enter on the new button opened
event 6993 from the portable copy ending at 6992. The timeline received focus on
phone and desktop, with no script errors or horizontal overflow. The preview used
the unpartitioned history format. The navigation suite also checked the bounded
history reader.

| Changed path | SHA-256 |
| --- | --- |
| `site/house.js` | `24dffa7d3bbebfe9490e6f3ad9a68f8b9d686007a6bc1e917b26181a06bc923b` |
| `tests/test_restore_room.py` | `f0237e5f69dbcbbe481f65ecaef81c873f5636f4708a61d891e390f97b85167b` |
