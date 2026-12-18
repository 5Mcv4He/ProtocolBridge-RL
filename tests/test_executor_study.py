from copy import deepcopy
import json
from unittest import TestCase
from research.phase_iii import suite, executor_review as sdk


class Dispatch(TestCase):
    def test_receipts(self):
        rows = [json.loads(x) for x in (sdk.ROOT/'sdk-replay.jsonl').read_text().splitlines()]
        self.assertEqual(sdk.offline(rows)['dispatches'],133)
        first = rows[0]
        doc = sdk.v.read(sdk.ROOT/'keep-study'/(first['trial']+'.json'))
        for key in ('observation','packet','transport'):
            altered = deepcopy(first['meter'])
            altered['dispatches'][0][key] = -1
            with self.assertRaises(ValueError):
                sdk.measure(doc,altered)

    def test_paired(self):
        selections = list(suite.choices(('keep-study','executor-study')))
        self.assertEqual(sum(z['executor']=='sdk' for z in selections),12)
        self.assertEqual(sum(z['sessions']==2 for z in selections),12)
        self.assertEqual(len(selections),150)
        rows = list(sdk.audit(sdk.ROOT/'executor-study'))
        report = sdk.compare(rows)
        self.assertEqual(report['sdk']['dispatches'],134)
        self.assertEqual(sum(report['paired'].values()),12)
        with self.assertRaises(ValueError):
            sdk.compare(rows[:-1])
