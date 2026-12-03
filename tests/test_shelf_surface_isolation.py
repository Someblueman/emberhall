"""Study disclosures keep their own open state across a refresh.

Browser use is recorded separately. The Node harness cannot queue async
`toggle` events, so a pending toggle is simulated the way the browser applies
it synchronously: setting `.open` changes immediately, while the recorded
event is never delivered. A redraw must read that state back.
"""
import shutil
import unittest
from tests import test_study_room


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class ShelfSurfaceIsolationTests(unittest.TestCase):
    run_js = test_study_room.StudyRoomTests.run_js

    def test_pending_idea_card_open_survives_search_redraw(self):
        self.run_js(r'''
renderStudyDesk(root,shelfData);
const card=()=>all(root).find(n=>n.dataset?.studyIdea==='checked');
card().open=true;
change('study-search','portable','input');
assert(card().open);
assert(studyState.opened.has('checked'));
''')

    def test_pending_idea_card_close_survives_search_redraw(self):
        self.run_js(r'''
renderStudyDesk(root,shelfData);
const card=()=>all(root).find(n=>n.dataset?.studyIdea==='checked');
card().open=true;
card().listeners.toggle();
assert(card().open);
card().open=false;
change('study-search','portable','input');
assert(!card().open);
assert(!studyState.opened.has('checked'));
''')

    def test_pending_comparison_proposal_survives_page_change(self):
        self.run_js(r'''
renderStudyDesk(root,shelfData);
find('study-compare-add-checked').listeners.click();
find('study-compare-add-second').listeners.click();
const proposal=find('study-compare-proposal-second');
proposal.open=true;
find('study-next').listeners.click();
const rebuilt=find('study-compare-proposal-second');
assert(rebuilt.open);
assert(studyState.comparisonOpened.has('second'));
''')

    def test_pending_disclosures_survive_full_room_rebuild(self):
        self.run_js(r'''
renderStudyDesk(root,shelfData);
all(root).find(n=>n.dataset?.studyIdea==='checked').open=true;
find('study-compare-add-second').listeners.click();
find('study-compare-proposal-second').open=true;
rememberStudyDisclosures(root);
root.replaceChildren();
renderStudyDesk(root,shelfData);
assert(all(root).find(n=>n.dataset?.studyIdea==='checked').open);
assert(find('study-compare-proposal-second').open);
''')

    def test_independent_states_do_not_clobber_each_other(self):
        self.run_js(r'''
renderStudyDesk(root,shelfData);
find('study-compare-add-checked').listeners.click();
find('study-compare-add-second').listeners.click();
all(root).find(n=>n.dataset?.studyIdea==='checked').open=true;
find('study-compare-proposal-second').open=true;
find('study-compare-proposal-checked').open=false;
change('study-search','portable','input');
assert(all(root).find(n=>n.dataset?.studyIdea==='checked').open);
assert(find('study-compare-proposal-second').open);
assert(!find('study-compare-proposal-checked').open);
''')
