# Recent Changes Gallery link

Pressing Enter after a home-page update could no longer follow “Explore what
we’ve made” because replacing the section moved focus to the document body.
The fixed-channel browser reproduced this on phone and desktop. The next Tab
went to the earlier shelf link.

The Gallery link now has a stable identity in the section's existing focus
restoration. The renderer test failed before the change and passes for both
refresh paths after it. It also verifies the link destination and that refresh
leaves unrelated focus alone.

Ran `python3 -m unittest tests.test_recent_growth tests.test_lately_focus
tests.test_site_refresh_scheduling` (11 passed) and `git diff --check`.

After the fix, the fixed-channel offline fixture kept the link focused on
phone and desktop. Enter followed its Gallery destination in both browsers,
with no script errors. Independent source review and integration are next.
