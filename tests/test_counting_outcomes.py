"""Outcome controls keep unknown results distinct from handoffs and process status."""
import shutil
import unittest
from tests import test_counting_work_trail as trail
from tests import test_counting_room as ledger


@unittest.skipUnless(shutil.which('node'), 'Node executes the renderer')
class CountingOutcomeTests(unittest.TestCase):
    run_js = trail.CountingWorkTrailTests.run_js

    def test_exact_outcomes_combine_with_existing_filters(self):
        self.run_js(r'''
runs[0].outcome='interrupted';runs[1].outcome='failure';
runs[2].outcome='<unknown>';runs[3].outcome='';runs[3].status='completed';
delete runs[4].outcome;runs[4].status='success';
runs.push({id:'future',outcome:'future-only',sequence:99});
const before=JSON.stringify(data);draw();
assert(!all(get('counting-outcome')).some(n=>n.textContent==='Outcome: future-only'));
change('counting-outcome','recorded:interrupted');
assert.match(text(get('counting-results')),/1 of 10/);
assert.equal(document.activeElement,get('counting-outcome'));
assert.match(text(get('counting-runs')),/fixture-0/);
change('counting-handoffs','without');assert.match(text(get('counting-results')),/0 of 10/);
change('counting-handoffs','all');change('counting-outcome','unrecorded');
assert.match(text(get('counting-results')),/2 of 10/);
change('counting-outcome','recorded:<unknown>');
assert.match(text(get('counting-results')),/1 of 10/);
assert(all(root).some(n=>n.tag==='option'&&n.textContent==='Outcome: <unknown>'));
assert(!all(root).some(n=>n.tag==='unknown'));
change('counting-outcome','all');assert.match(text(get('counting-results')),/10 of 10/);
assert.equal(JSON.stringify(data),before);
''')

    def test_history_and_task_return_keep_outcome(self):
        self.run_js(r'''
runs[0].outcome='interrupted';draw();change('counting-outcome','recorded:interrupted');
get(followId).listeners.click();render();get('workshop-run-ledger').listeners.click();
assert.equal(get('counting-outcome').value,'recorded:interrupted');
assert.match(text(get('counting-results')),/1 of 10/);
frame=created;index=0;draw();
assert.equal(get('counting-outcome').value,'recorded:interrupted');
assert.match(text(get('counting-results')),/0 of 0/);
assert(all(get('counting-outcome')).some(n=>n.value==='recorded:interrupted'));
frame=data.frames[2];index=2;draw();assert.match(text(get('counting-results')),/1 of 10/);
''')

    def test_selection_resets_page_and_repeated_draw_keeps_it(self):
        self.run_js(r'''
draw();get('counting-next').listeners.click();assert.equal(countingState.page,1);
change('counting-outcome','recorded:success');assert.equal(countingState.page,0);
get('counting-next').listeners.click();draw();
assert.equal(get('counting-outcome').value,'recorded:success');
assert.equal(countingState.page,1);assert.match(text(get('counting-results')),/showing 9–10/);
''')

    def test_periodic_refresh_keeps_focus_and_result(self):
        harness = ledger.CountingRoomTests()
        data = harness.paging_data()
        data['frames'][1]['runs'][0]['outcome'] = 'interrupted'
        result = harness.run_harness({
            'data': data, 'index': 1, 'current': False, 'selected': 'counting',
            'testFocusId': 'counting-outcome',
            'actions': [{'id': 'counting-outcome', 'value': 'recorded:interrupted'}],
        })
        self.assertEqual(result['focusPreserved'], 'counting-outcome')
        self.assertIn('1 of 17', result['refreshedResults'])
        self.assertTrue(result['frameUnchanged'])
