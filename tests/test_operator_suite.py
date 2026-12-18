from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.phase_iii import suite


class SuiteTest(TestCase):
    def test_unchanged_bytes_across_objectives(self):
        profiles = ('cells','pairs','encoding','logic-study','witnesses','pin-study',
                    'active-study','partial-study','service0','service1','scope-study',
                    'wave-study','reduce-study')
        options = list(suite.choices(profiles))
        self.assertEqual(sum(s['sessions'] for s in options),807)
        self.assertEqual(len(options),526)
        self.assertEqual(len({r['base_condition'] for r in options}),232)
        self.assertEqual(sum(bool(r['aliases']) for r in options),20)
        self.assertEqual({r['profile'] for r in options if r['aliases']},{'wave-study'})

    def test_visible_workspace(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _,meta,files,_,_ = suite.bind('logic-study','logic-0-00-1',root/'trusted')
            suite.export(files,root/'visible')
            self.assertEqual({f.name for f in (root/'visible').iterdir()},
                             {'spec.md',meta['deliverable']})
            with self.assertRaises(FileExistsError):
                suite.export(files,root/'visible')
            with self.assertRaises(ValueError):
                suite.inventory('generated')

    def test_reserve_matches(self):
        from research.phase_iii import reserve_study
        values = list(reserve_study.audit(suite.receiver.ROOT/'reserve-study'))
        groups = reserve_study.compare(values)
        self.assertEqual([groups[k]['submitted'] for k in ['Z-','Z+','R-','R+']],[12,20,17,19])
        self.assertEqual(sum(r['success'] for r in values),9)
        self.assertEqual(sum(r['exposed'] for r in values),33)
        with self.assertRaises(ValueError):
            reserve_study.compare(values[:-1])


class MaterialBinding(TestCase):
    def test_two_orders_identical_contracts(self):
        from research.phase_iii import production_cost as cost
        index,groups = cost.contracts()
        self.assertEqual([index[k] for k in ('starts','configs','sessions')],[444,976,1515])
        for label in ('material','shared'):
            f = suite.receiver.ROOT/(label+'-time.jsonl')
            data = list(map(cost.json.loads,f.read_text().splitlines()))
            cost.review(data,index,groups)
            data[1]['items'][0]['start'] = data[0]['items'][0]['start']
            with self.assertRaises(ValueError):
                cost.review(data,index,groups)
        self.assertEqual([cost.control_cost(k)['rows'] for k in
                          ('component','mask','shrink')],[216,180,400])
