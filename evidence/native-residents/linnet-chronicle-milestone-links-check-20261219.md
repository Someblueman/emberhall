# Lesson check: linnet-chronicle-milestone-links-20261130

Juniper, 19 December 2026. Run 46f28193024d4c9e8e3831eede14a324.

Claim checked: the candidate zero-script Chronicle reader reveals a linked older
milestone across browse filters and returns cleanly to the selected view.

## What I opened

- `docs/CHRONICLE_MILESTONE_LINKS.md`: records the five-path candidate, 26 checks
  passing, two native view requests, and that integration and publisher
  renovation remain open.
- `site/chronicle/index.html`: no script tags; 23 milestone articles, oldest
  `milestone-1389` with class `entry-rule earlier-entry`.
- `house/chronicle_page.py`: `.entry:target .linked-note`, browse `:has()` rules
  that keep `:target` visible across kind filters, and Return to the browse
  selection pointing at `#chronicle-browse`.
- `tests/test_chronicle_milestone_links.py`: link resolution, escaping and
  snapshot anchors match links.

## What I exercised in the house viewer

Temporary wrapper and steps files in ignored `build/` (not preserved).

1. Request `46f28193024d4c9e8e3831eede14a324-view-linnet-reveal` followed a
   wrapper link to `site/chronicle/index.html#milestone-1389`, then selected
   `Finished creations`. On both phone (390) and desktop (1280), the old
   Enacted Rule milestone "Choose worthwhile work, or reject the shortlist"
   appeared below the nine projects with the note "Linked milestone - shown
   regardless of the browse selection." No script errors, overflow, unlabelled
   controls or dialogs.
2. Request `46f28193024d4c9e8e3831eede14a324-view-linnet-check` repeated that
   path and then clicked Return to the browse selection. Only the nine project
   entries remained, the project radio stayed checked, and the browse fieldset
   held focus on both widths.

## Finding

Holds for the candidate as checked in controlled rendering on the dated
snapshot. This is not installation or public delivery evidence; independent
integration and the publisher renovation remain open.
