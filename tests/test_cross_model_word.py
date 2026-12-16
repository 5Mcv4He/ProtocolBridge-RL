import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from research import cross_model_word as probe, cross_model_boundary as boundary
from research import cross_model_word_tests as tests, cross_model_word_session as session
from research.cross_model_word import ROOT, read, sha
from research.cross_model_coverage import table


class Isolation(unittest.TestCase):
    def test_minimum(self):
        self.assertEqual(tests.qualify_minimum(),[2,3,4])
        for x in (0,1,255,256,2**32-1):
            self.assertEqual(tests.predict(x),(True,not x,False,x>>8==0))
        for case in ([],[[False,0]],[[1,True]],[[1,0],[1,2]],[[2**32,0]],[[0,1]],[[1.5,0]],
                     [[1,0],[2,0],[3,2],[4,2]]):
            with self.assertRaises(ValueError):
                tests.parse(json.dumps(case).encode())

    def test_controls(self):
        bank=read(ROOT/'word-controls.json')
        receipt=read(ROOT/'word-native.json')
        self.assertEqual(receipt['source'],sha(session.__file__))
        self.assertEqual(receipt['bank'],sha(ROOT/'word-controls.json'))
        self.assertEqual(bank['producer'],sha(tests.__file__))
        self.assertEqual(receipt['public'],['FAIL','INVALID','PASS'])
        with TemporaryDirectory() as tmp:
            self.assertEqual(tests.material(Path(tmp)/'task'),bank['materials'])
        for key,group in bank['results'].items():
            self.assertEqual(set(group),{'public','terminal','heldout'})
            for row in group.values():
                if key=='invalid':
                    self.assertIsNone(row['reward'])
                    self.assertNotIn('simulations',row)
                else:
                    self.assertEqual((row['compiles'],row['simulations']),(6,18))
                    self.assertEqual(row['reward'],int(key in ('alternate','both_delays')))
                    self.assertEqual(row['distinct_signatures'],3 if key in ('no_high','no_low','no_zero') else 4)

    def test_phases(self):
        bank=read(ROOT/'word-probes.json')
        self.assertEqual(bank['observer'],sha(probe.__file__))
        self.assertEqual(bank['bench'],sha(probe.BENCH))
        for trial,group in bank['results'].items():
            variants=probe.variants(trial)
            for k,e in group.items():
                self.assertEqual(e['source'],probe.sha256(variants[k].encode()).hexdigest())
                self.assertEqual(len(e['cases']),8)
                for v in e['cases']:
                    self.assertEqual(v['stable'],len(set(zip(v['strobes'],v['payload'])))==1)
                    self.assertEqual(v['correct_data'],all(x==v['data'] for x in v['payload']))
                    self.assertEqual(v['full_word'],all(x==15 for x in v['strobes']))
                    self.assertEqual(len(v['payload']),2+v['waits'])
        with self.assertRaises(ValueError):
            probe.observe('',0,0)

    def test_final_pair(self):
        data=read(ROOT/'window-writes.json')
        self.assertEqual(data['bench'],sha(boundary.BENCH))
        self.assertEqual(data['observer'],sha(boundary.__file__))
        for provider,group in data['results'].items():
            variants=boundary.changes(provider)
            for k,r in group.items():
                self.assertEqual(r['source'],probe.sha256(variants[k].encode()).hexdigest())
                self.assertEqual([e['address']-boundary.BASE for e in r['cases']],list(boundary.OFFSETS))
                for event in r['cases']:
                    inside=boundary.BASE<=event['address']<boundary.LIMIT
                    if inside:
                        self.assertEqual('strobes' in event['issues'],any(s[1]!='f' for s in event['bus']))
                        self.assertEqual('setup_data' in event['issues'],event['bus'][0][2]!='12ab34cd')
                    else:
                        self.assertEqual('outside_transfer' in event['issues'],bool(event['selected']))
                self.assertEqual(r['passed'],sum(not e['issues'] for e in r['cases']))
                self.assertEqual(r['passed']==7,k=='combined')

    def test_coverage(self):
        rows=table(checkpoint=14)
        self.assertEqual(len(rows),154)
        self.assertEqual(sum(r['scope']=='bound' for r in rows),148)
        def total(key):
            return sum(r[provider+'_'+key] for r in rows for provider in ('deepseek','qwen'))
        self.assertEqual(total('pending'),874)
        self.assertEqual(total('tokens'),751105)
        self.assertEqual(total('interrupted'),3)
        self.assertEqual(total('fail'),5)
        self.assertEqual(total('pass'),6)
