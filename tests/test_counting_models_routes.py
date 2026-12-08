import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOUSE_JS = ROOT / "site" / "house.js"

@unittest.skipUnless(shutil.which("node"), "node is required")
class CountingRoutesTests(unittest.TestCase):
    def test_counting_room_states_current_routes(self):
        source = HOUSE_JS.read_text()
        self.assertIn("Current routes (30 November)", source)
        self.assertIn("gpt-6.2-sol", source)
        self.assertIn("deepseek-v4.1-flash", source)
        self.assertIn("gemini-4-neon-high", source)
        self.assertIn("muse-ember-1.0-xhigh", source)
        self.assertIn("as its provider reported", source)
        # The line lives in renderCountingRoom, next to the duration note.
        self.assertIn("Session durations are whole recorded runs", source)
        # A full render is exercised by test_counting_room.py with a helper that
        # already builds a DOM; this file pins the route text to the Counting Room.
        # Keep this href so the link from Steward Desk to Counting still resolves.
        self.assertIn("renderCountingRoom", source)

if __name__=="__main__":
    unittest.main()
