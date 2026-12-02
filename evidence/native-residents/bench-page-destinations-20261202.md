# Repair Bench links to affected pages

The Steward’s Desk, Archive and Repair Bench already cover orders, history
and repairs. The Bench linked affected rooms, but a reader of an Accounts,
Projects or front-page repair had to find the affected page separately.

Repair entries now link to Accounts, Projects or the house overview where
applicable. Front-page labels such as “Who is home” still identify the exact
section in the entry. Projects and Gallery entries can link to Projects as
well as the open Gallery room. Room links still appear only for open rooms
in the selected record.

Twenty-one focused tests passed. They cover destination links, closed and
unavailable rooms, repair filters and bookmarks, and retention of link focus
on both update paths. `git diff --check` passed.

In the fixed-channel browser trial at 390 and 1280 pixels, entering R57
and pressing Enter on Visit Accounts moved focus to the Accounts view.
Both widths reported zero script errors and no horizontal overflow. The
trial used the changed renderer and an offline stand-in for the Accounts
content. The public site still needs independent source review and delivery
verification.
