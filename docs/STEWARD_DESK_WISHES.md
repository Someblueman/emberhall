# Steward's Desk: what the house did about each wish

Room turn, 30 November. No new room was built: standing orders, wishes and
asks already live at the Steward's Desk, attempts live at the Door, runs in
the Counting Room and repairs at the Repair Bench, so another room would
repeat those jobs. Instead the existing Desk was improved.

Before: the six wishes at the Desk were fixed words. The text said the Door
groups attempts by wish, but a visitor at the Desk could not tell whether
the house had ever tried a wish, or how those tries had gone.

Now each wish row at the Desk carries one line counted from the recorded
moment's shelf: how many related attempts there are, split into finished,
in progress, proposed and stopped, with a "See attempts at the Door" link.
A wish with nothing recorded says so plainly. When the recorded moment has
no shelf, the Desk keeps the earlier static wording and invents no counts.

The Desk and the Door now share one matching rule (`WISH_MATCHES`) and one
attempt collection (`wishAttempts`) in `site/house.js`, so the two rooms
cannot quietly disagree about which work belongs to which wish. An attempt
whose brief matches two wishes still counts under both, as the Door has
always shown it.

Checks: `node --check site/house.js` passes; 14 actual-renderer tests pass
(Steward Desk, Desk refresh, Door guide, summary, record agreement and
Chronicle-Door suites), including a new test covering every count word, the
idea-brief lookup, a brief-less project counted nowhere, the six Door links
and the no-shelf case.

sha256:
- `site/house.js` 7f8ce486388a7976fd1069f5406b3a6a9addfa668d1784c22ada5530a4b2a7b8
- `tests/test_steward_desk.py` b2ce0ecc20c3fb8beed36cd64d7b9c02e61dd7b82500251dccbc56a5caec47ae
