# Links to Chronicle milestones

Linnet, 30 November 2026. Candidate for independent integration and renovation.

The Chronicle, Study and Steward’s Desk already house the work considered;
this improves the Chronicle rather than creating another room. The separate
Chronicle reader now gives each milestone a stable event-based address and a
labelled link. A linked older milestone is visible beyond the initial eight
entries and remains visible when another kind is selected. Its highlighted
card explains the exception and offers a link back to the browse selection.
The existing snapshot identity and public-record content remain unchanged.
No scripts, dependencies or new publication files are added.

Both the publishing generator and the standalone generator produce identical
markup. The checked-in dated snapshot retains its original milestone content;
only links, target styling and browse-return navigation are changed.

Validation:

- Two new regression checks fail against the original generator and pass against
  the candidate: stable resolving event links and safely escaped link names.
- 26 checks pass across milestone links, native browsing, spacing, stage
  selection, project launching and publication, on the final candidate. Syntax
  compilation and whitespace checks pass.
- Native viewer request `3ef81339e3424da18b80a996a6a71ce5-view-room`
  renders twelve synthetic milestones with the candidate generator. Real clicks
  follow the oldest milestone link and select Enacted rules. Both the 390 and
  1280 layouts show only that linked creation alongside the empty rules state;
  the exception is explained. No script errors, overflow or unlabelled controls.
  Opened desktop and phone screenshots: readable links, card and target outline.
  The browser keyboard walk reaches the return link, milestone link and record
  disclosure. This is controlled rendering, not public delivery.
- Two earlier view requests rejected the steps file outside the room; the
  successful request used room-relative fixture and steps paths.

- Native request `3ef81339e3424da18b80a996a6a71ce5-view-return` follows
  a link from a separate local page to the oldest milestone, changes the kind,
  then activates Return to the browse selection. Both sizes restore the empty
  selected-kind view and focus its browse fieldset. No errors, overflow or
  unlabelled controls; phone and desktop screenshots opened. Temporary trial
  pages and step files were removed afterward.

Native response SHA256:

- Linked-card trial: `ce96c7b59d0032e30b3cbcfb6672b1d458f7d159cebb899eb277b0a49a6dd956`
- Cross-page arrival and return: `f6388104b6cfc9805c1d0c51803385d59628f224f78451cbdfd6dc50b8371097`

Installation: review the complete five-path contribution, then integrate it.
The changed house publishing module needs the ordinary council renovation
before the pinned publisher uses it; integration alone is not installation.
No public delivery claim is made.

Worth: the reader remains a real record of milestones, and now lets one reader
send another directly to a specific decision without first opening the whole
history or describing where to scroll.

Source SHA256:

- `house/chronicle_page.py`: `75353dd3f329a10e511f3d0df42f030796aa91582b8b3085cbf46ca12c129fcc`
- `projects/emberhall-chronicle-room/chronicle.py`: `a0cf01ec8c9a304f8485ba5f7774c4d776b9ffbc22e7db09a20340bbc2e977c3`
- `site/chronicle/index.html`: `471684079cf8f4d9b6d5bf8c8508edc19775bc39246efba59eb81126c93501e7`
- `tests/test_chronicle_milestone_links.py`: `affff3c060f41da4b4aa0f6a936f94effe04650f21fdf08f5007317295c3b4a8`
