"""Renderer tests for the Salvage copy-retention note and recovery links."""
import shutil
import unittest
from tests import test_salvage_room as salvage


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class SalvageHouseCopiesTests(unittest.TestCase):
    run_js = salvage.SalvageRoomTests.run_js

    def test_copy_note_keeps_originals_and_gates_removal(self):
        self.run_js(r'''
renderSalvageRoom(root);
const note=find('salvage-copy-note');
assert(note,'copy note is present');
const noteText=text(note);
assert.match(noteText,/packing a finished run into its verified archive keeps the originals in place/);
assert.match(noteText,/copying never deletes/);
assert.match(noteText,/may remove the covered mailbox and log files, but only after checking every byte against that archive/);
assert.match(noteText,/if the archive does not cover them, they stay/);
''')

    def test_copy_note_does_not_imply_every_run_archived(self):
        self.run_js(r'''
renderSalvageRoom(root);
const noteText=text(find('salvage-copy-note'));
assert.match(noteText,/Not every run is archived/);
assert.match(noteText,/only finished runs whose archive verifies are eligible/);
assert.match(noteText,/fails verification is kept and marked/);
const idx=noteText.indexOf('every run is archived');
assert(idx>0&&noteText.slice(idx-4,idx)==='Not ','the only every-run claim is the negation');
''')

    def test_toolshed_link_points_into_the_house(self):
        self.run_js(r'''
renderSalvageRoom(root);
const link=find('salvage-toolshed-link');
assert(link,'toolshed link is present');
assert.equal(link.tag,'a');
assert.equal(link.href,'#room/toolshed');
assert.match(text(link),/Tool Shed/);
''')

    def test_existing_drill_still_works(self):
        self.run_js(r'''
renderSalvageRoom(root);
assert.equal(salvageCases.length,6);
assert.equal(find('salvage-progress').textContent.startsWith('Your turn'),true);
click('salvage-choice-0');
assert.equal(Object.keys(salvagePractice.answers).length,1);
assert.match(text(find('salvage-result')),/winter bytes survived/);
click('salvage-reset');
assert.equal(Object.keys(salvagePractice.answers).length,0);
assert(find('salvage-toolshed-link'),'copy note survives reset');
const guide=find('salvage-recovery-guide');
assert.equal(guide.tag,'a');
assert.match(text(guide),/house journal recovery guide/);
assert.match(guide.href,/\/docs\/RESUME\.md$/);
assert.match(find('salvage-worksheet').href,/\/recovery-worksheet\.md$/);
''')


if __name__ == "__main__":
    unittest.main()
