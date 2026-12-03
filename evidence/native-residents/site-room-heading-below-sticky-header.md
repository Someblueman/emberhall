# Keep the Gallery card clear of the sticky header

Task `site-room-heading-below-sticky-header`. In the network-refused house browser, an offline snapshot fixture opened Gallery through the room chooser and measured viewport positions after the same scroll into view that visitors get. At 390 px the original card began at y=70 while the sticky status bar ended at y=91, covering the card’s first 21 px. The title itself began at y=112. At 1280 px the card began at y=120, below the bar at y=102. Both openings focused the room card. The first fixture had an unrelated missing Study script URL, corrected for the follow-up views.

Removed the narrow-layout 70 px scroll margin override in `site/house.css`, so the opened room uses the existing 120 px offset on both layouts. Navigation and skip-link tests passed (7 tests). `git diff --check` passed.

With the historical status and Return to latest button visible, the 390 px trial moved the title from y=112 to y=162 while the sticky status ended at y=132. The title went from 20 px under the bar to 30 px clear of it. At 1280 px the title stayed at y=162 and the status bar ended at y=106 in both trials. Both views kept focus on the room card and reported no script errors. The witness is an offline replay.

Stylesheet SHA-256 `da80f8ad88c3b88881695d6d1661bc4af0ad123071686d1928fdbc3c630b95c3`.
