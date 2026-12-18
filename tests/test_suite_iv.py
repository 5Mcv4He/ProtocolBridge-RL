"""Verify consumer boundaries with actual public records, not fabricated transcripts."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

from research.phase_iv import reader,suite,delivery


class Consumption(TestCase):
    def test_profiles(self):
        rows = list(suite.catalog().values())
        counts = suite.counts(rows)
        self.assertEqual([counts[k] for k in ('sources','contracts','starts','artifacts','configurations','slots')],
                         [6,52,447,334,1364,1396])
        for r in rows:
            for s in r['slots']:
                slot = suite.index(s['profile'])[s['trial']]
                self.assertEqual(delivery.configuration(slot,r['file']),r['key'])
            if len(r['slots'])>1:
                self.assertEqual(r['source'],'pin')
                self.assertEqual({s['profile'] for s in r['slots']},{'pin-scope','pin-budget'})

    def test_public_and_interruptions(self):
        for name in ('page-budget','scan-repair'):
            schemas = set()
            for row,d in suite.budget.records(name):
                if d['schema'] in schemas:
                    continue
                schemas.add(d['schema'])
                row['parent'] = d['slot'].get('parent_trial')
                reader.verify(row,d,set(),{})
                with self.assertRaises(ValueError):
                    reader.verify(dict(row,source='0'*64),d,set(),{})
                with self.assertRaises(ValueError):
                    reader.verify(row,dict(d,heldout={}),set(),{})
            self.assertGreaterEqual(len(schemas),2)

    @skipUnless(os.environ.get('PB_IV'),'Requires Icarus installation prefix')
    def test_offline_run(self):
        prefix = Path(os.environ['PB_IV'])
        profile = 'scan-repair'
        row,d = next((r,d) for r,d in suite.budget.records(profile) if r['candidate'])
        def send(i,body,timeout):
            receipt = d['calls'][i-1]
            self.assertEqual(suite.v.api.digest(body),receipt['request'])
            return receipt['response']
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'run'
            result = suite.run(profile,row['trial'],out,send,prefix)
            for key in ('trace','terminal','audit','submission'):
                self.assertEqual(result[key],d[key])
            with self.assertRaises(ValueError):
                suite.run(profile,row['trial'],out,send,prefix)
            grade = suite.evaluate(profile,row['trial'],out/'input'/'target.sv',Path(tmp)/'grade',prefix)
            self.assertEqual(grade['terminal']['reward'],0)
            self.assertEqual(grade['terminal']['source_sha256'],row['start'])

    def test_current_scope(self):
        self.assertTrue(set(suite.CURRENT).isdisjoint(suite.ARCHIVE+suite.RESEARCH_ONLY))
        rows = list(suite.catalog(suite.CURRENT).values())
        self.assertTrue(all(r['current'] and not r['historical_only'] for r in rows))
        actual = suite.counts(rows)
        self.assertEqual([actual[k] for k in ('sources','contracts','starts','artifacts','configurations','slots')],
                         [6,52,392,274,1471,1503])
