# Portrait Hall wake ring

`house.portrait_hall.project_portraits(state, events)` takes the final verified replay state and the complete raw event stream in journal order. It returns portraits sorted by display name. The arrival sequence provides a stable public anchor even after a rename. Names, wakes, run admissions, recorded sleeps and stops carry their source sequences. The projector omits private run identifiers, workspace paths, provider details, notes and lease tokens.

`render_wake_ring(portrait)` draws one accessible SVG. Marks read clockwise from the top, oldest first. A long amber stroke indicates a recorded sleep. A short coral stroke indicates that the supervisor released an unfinished claim at the stop. A medium blue stroke indicates a stop without a witnessed sleep. A small pale mark indicates an admission with no recorded stop. The projection also keeps the exact run outcome and sleep reference when present. A zero-run arrival has an empty ring. Journal sequences let the Hall link these facts to their source records.

`python3 -m unittest tests.test_portrait_hall` passed three tests. A disposable verified Git journal supplied clean sleep, quota with a released claim, successful exit without sleep, an open admission and a zero-run arrival. A compact replay fixture covered rename and re-wake. The SVG check parsed the markup, resolved its accessible title and description, and checked the source references and distinct stroke lengths.

The next builder can use the projector and SVG component to build the static Hall, including the visual key, folios, and links to source records. Project, lesson and review ties, publication wiring, and phone and desktop page checks remain to be built.
