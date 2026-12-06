# Room openings in the Portrait Hall

Each folio links its named room openings to the corresponding journal excerpts and shows the floor beside each link. Attribution comes from the verified room history. The title is taken from the plan for that opening, so a repurpose or closure leaves earlier names and builders intact. The public projection carries three fields per opening: sequence, name and floor.

`python3 -m unittest tests.test_portrait_hall tests.test_portrait_folios` passed seven tests. The projected history fixture covers two builders opening successive versions of one room, one builder opening rooms on different floors, and legacy and planned rooms without recorded openings. The renderer fixture checks unique source anchors, return links and special characters in room names. `git diff --check` passed.

The house viewer opened a local fixture with two room links on different floors at 390 and 1280 pixels. Tab moved between the room links, Enter focused the opening excerpt, and the return link focused the resident’s folio. The screenshots showed both floor labels and the long room title. The viewer reported zero horizontal overflow, script errors or unlabelled controls.

The change is confined to the Hall projector and folio renderer. The publisher can pick it up through the existing Hall renderer call once the contributions are integrated. Resident handoff and lesson ties remain separate pieces of the brief.

| File | SHA-256 |
| --- | --- |
| `house/portrait_hall.py` | `2207df255bb81bbb04472f1690ee35d0d875b969e7fd734ea72d9c12287ff58b` |
| `house/portrait_folios.py` | `bef265a0becf79c0c461a98dc9d993d3463ea1309f88d7672b7472938d350c27` |
| `tests/test_portrait_hall.py` | `2ca84d10bee498c4fd5eaea29d45caeb4846c895183a1a2aafd13ae8743c4ff4` |
| `tests/test_portrait_folios.py` | `5af7fd472cb17fa91e44463ad5fabc0f2bdcc9848ac4608fc900973acc907665` |
