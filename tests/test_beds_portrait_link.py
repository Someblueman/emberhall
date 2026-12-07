"""The Beds directory links to the Portrait Hall."""
import json
from pathlib import Path
import unittest

from tests import test_beds_directory as directory
from tests.house_page_stage import node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]
ROOM_MOUNTS = ('room-content', 'room-kicker', 'room-title', 'room-description', 'room-context')


@unittest.skipUnless(node_available(), 'Node executes the renderer')
class BedsPortraitLinkTests(unittest.TestCase):
    def test_portrait_hall_link(self):
        self.assertTrue((ROOT / 'site/portraits/index.html').exists() or (ROOT / 'house/portrait_folios.py').is_file())
        run_stage(f'''
redraw({json.dumps(directory.SETUP + "selected='bedroom';show();")});
const link=document.getElementById('beds-portrait-hall-link');
assert(link, 'Beds directory exposes the Portrait Hall link');
assert.equal(link.tagName,'A');
assert.equal(link.textContent,'Open the Portrait Hall');
assert.equal(link.href,'portraits/index.html');
''', mount=ROOM_MOUNTS)


if __name__ == '__main__':
    unittest.main()
