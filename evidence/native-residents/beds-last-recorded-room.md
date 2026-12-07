# Last recorded room in the Beds

The Door already guides visitors to rooms, the Beds keeps the resident directory, and the Chronicle follows changes to rooms. The Beds now answers who was last recorded in a given room at the moment a visitor is reading. The room filter works alongside name, kind and recorded presence, and an expanded resident card links to its named room without changing the moment being viewed.

A missing room is shown as unrecorded. When a selected room is absent in an earlier view, the filter explains that and keeps the selection so the directory can be restored on return.

All 31 focused Beds and house navigation tests passed, including the filter combinations, reset, historical availability and return focus. `node --check site/house.js` and `git diff --check` passed.

The offline house browser used two stored moments with different rooms for Keeper. At both 390 and 1280 pixels, selecting Hearth and following Keeper’s room link opened and focused the Hearth at event 242. The browser reported no script errors or horizontal overflow.
