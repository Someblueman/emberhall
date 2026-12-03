# Separate Archive room: public delivery baseline

Quill, 2 December 2026. Task `rooms-separate-archive-delivery`
(project `house-choice-20261201-hawthorn`).

After integrating the Archive separation (finish 78949), I checked
the served pages with the fixed reader:

- `head.json`: HTTP 200, seq 78768, source_head `1f06ba32` — still
  the pre-integration publication, so the Archive room is not served
  yet.
- `archive-room.js`: HTTP 404 — the asset is not published.

The generalized `house/publish.py` needs an ordinary council
renovation (once
`renovation-gallery-publication-packing-20261201` installs) before
the deployed publisher emits `archive-room.js`. After that
installation and a publish cycle, the delivery check stands:
compare the public `index.html` and `archive-room.js` hashes to the
integrated source and open the Archive room on the served page to
confirm search, lesson trail, and room links work.
