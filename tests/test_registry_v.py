import unittest
from copy import deepcopy
from research.phase_v import registry as index


class RegistryTests(unittest.TestCase):
    def test_whole_population(self):
        data = index.report()
        stage = data['stage']
        self.assertEqual((stage['starts'],stage['complete'],stage['submitted']),(6049,6045,5612))
        self.assertEqual((stage['raw_success'],stage['correct'],stage['failed'],stage['null']),
                         (2329,2294,3028,727))
        self.assertEqual(len(list(index.query(current_reward=None,submitted=True))),290)
        self.assertEqual(len(list(index.query(reward=1,current_reward=0))),35)
        self.assertEqual(len(list(index.query(current_repair=True))),636)
        self.assertEqual(len(list(index.query(outside_panels=True))),62)
        self.assertEqual(len(list(index.query(industrial_check=True))),655)
        for values in data['by'].values():
            for key in ('starts','correct','failed','tokens','requests'):
                self.assertEqual(sum(row[key] for row in values.values()),stage[key])
        self.assertEqual(data['by']['study_role']['standard']['complete'],609)

    def test_receipt_and_reassessment(self):
        archived = index.trace('frames-round1-033')
        self.assertEqual(archived['record']['current_reward'],0)
        self.assertEqual(archived['transcript']['audit']['reward'],1)
        self.assertFalse(index.trace('vstd-4-v-6a84431f05de3b')['record']['reviewed'])
        for key in ['probe-v1-w1-01','flow-v1-w1-01','stops-v1-w1-03']:
            item = index.trace(key)
            doc = deepcopy(item['transcript'])
            doc['submission'] += ' '
            with self.assertRaisesRegex(ValueError,'Edited submission'):
                index.check(item['record'],doc)
        with self.assertRaises(ValueError):
            list(index.query(nonexistent=True))
        with self.assertRaises(ValueError):
            index.trace('nonexistent')

    def test_published_denominators(self):
        study = index.report()
        doc = (index.ROOT.parents[1]/'docs/trial-index.md').read_text()
        fields = ('starts','submitted','correct','failed','null','repairs')
        for item in [*study['by']['study_role'].values(),study['stage']]:
            values = '|'.join(f'{item[k]:,}' for k in fields)
            self.assertEqual(doc.count('|'+values+'|'),1)
        self.assertEqual(study['resources']['requests'],study['stage']['requests'])
