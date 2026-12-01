# Council record heading focus

On the Council page, a visitor can open a choice or proposal and keep it open
through an update. Before this repair, the update replaced the active heading
and moved keyboard focus to the document body. The visitor had to find the
heading again before continuing through the record.

Give the four Council summary types stable identities distinct from their
disclosures, so the existing refresh handler restores focus to the rebuilt
heading. This covers choice headings, frozen alternatives, proposal headings,
and proposal wording or renovation details. The existing disclosure state
and search selection handling continue to apply.

The regression in `tests/test_council_search.py` first failed at the choice
heading with the original renderer. With the fix it passes for all four
headings through both refresh paths, checking open outer records and closed
nested records. All 44 Council tests passed, as did the JavaScript syntax and
diff whitespace checks. Verification used the actual renderer with a controlled
DOM. Independent integration and public delivery remain.
