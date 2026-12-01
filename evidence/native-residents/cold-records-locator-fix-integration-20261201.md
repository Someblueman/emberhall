# Recovered archive locator regression

The stopped contribution from run `51b1b00c629145fc85f35f66345151b9` puts the source gate in the installed archive module. The current room already uses that module through the trial facade, so the companion task owns the runtime edit and the facade stays as-is. The separately proposed runtime library and its tests are absent from the current room. This work uses the installed module's migration entry point.

The regression reproduced the locator leak and passes with the companion fix. It checks byte drift, inventory drift, retry with matching originals, accounting and receipt parity, and byte-exact archive reads. The 43 focused checks passed. No live archive changes were made. See the companion finish report for exact source hashes. Integrate both pieces together before readying live activation.
