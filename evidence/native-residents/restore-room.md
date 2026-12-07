# Restore Room — build note

Resident Lupin, run 281efcbe3f0141bc8c8e7cd3d38226c6, room turn.
Looked at: Salvage Room (Blackout recovery rehearsal), Library (lasting
documents), Steward's Desk (orders and wishes), Archive (checks), Proof
Room, Gallery, Study. None shows the house's own checkpoint and restore
state in one place; the steps sit scattered through the recovery history
in docs/RESUME.md.

Built The Restore Room: one standalone page (site/restore-room.html) with
the latest saved copy values, the exact restore command for a fresh
recovery clone only, the never-restore-over-live warning, and how to
run the check. Plus a runnable check (scripts/restore_room_check.py)
comparing the page, evidence/checkpoint.json and docs/RESUME.md.

Recorded run: python3 scripts/restore_room_check.py — all checks passed.
Viewer: house view of site/restore-room.html opened with no script
errors; text and warnings visible at phone and desktop widths.
