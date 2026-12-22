from collections import Counter
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from research.phase_v import exposure as x


class Exposure(unittest.TestCase):
    def test_iterator_preserves_indirect_links(self):
        rows = [dict(trial=k,eligibility=k=='train',panel_collision=False,
                     collision_group=k,joint=joint) for k,joint in
                [('train','one'),('bridge','one'),('other','two')]]
        edges = [dict(owners={'bridge':'other'},readers={'other':'other'},length=8),
                 dict(owners={'panel':'diagnostic'},readers={'other':'other'},length=7)]
        with patch.object(x.c,'metadata',return_value={'identities':'id','root':'root'}), \
             patch.object(x.consume,'authenticated',side_effect=lambda path,pin: rows if pin=='id' else []), \
             patch.object(x.consume,'rows',return_value=[]):
            expected = x.c.partition(None,None,edges)
            self.assertEqual(expected,x.c.partition(None,None,iter(edges)))
            self.assertEqual(expected['whole']['blocked'],['train'])
            self.assertEqual(expected['sensitivity_ge8']['remaining'],['train'])

    def test_two_directions_and_normalized_only(self):
        a,b = x.Surface(),x.Surface()
        a.labels['short'] = (2,)
        a.answers['short'].update(['foo','bar'])
        b.prompts['input'] = (2,2,4)
        b.text['input'].add('bar only')
        a.labels['long'] = (3,4,5,6,7,8,9,10)
        a.answers['long'].add('only')
        self.assertEqual(list(x.contacts(a,b)),[('long','input',8,['text']),
                                               ('short','input',1,['text','tokens'])])
        self.assertEqual(list(x.contacts(b,a)),[])

    def test_export_tampering(self):
        rows = [dict(kind='engineering_control',partition='diagnostic',problem='job',messages=[k])
                for k in ('one','two')]
        allowed = dict(problem='job',template='group',approved=x.approved(rows)['job'])
        with patch.object(x,'published',return_value=({'exposures':'pin'},[allowed])):
            self.assertEqual(x.authorize(rows[::-1],'group'),'pin')
            for edited in (rows[:-1],rows+[rows[0]],[dict(rows[0],messages=[]),rows[1]],
                           [dict(rows[0],partition='train'),rows[1]]):
                with self.assertRaises(ValueError):
                    x.authorize(edited,'group')
            with self.assertRaises(ValueError):
                x.authorize(rows,'other')

    def test_current_evidence(self):
        summary,rows = x.published()
        self.assertEqual((len(rows),summary['historical'],summary['prior_controls']),(146,4321,508))
        self.assertEqual(Counter(r['template'] for r in rows),{'stream-ownership-1':76,'production-test-v1':70})
        self.assertEqual(summary['by_problem'],{'direct':{'initial':20},'inbound':{'short/text+tokens':54}})
        self.assertEqual(summary['prior_candidates'],summary['partition']['after'])
        self.assertEqual(summary['unique_labels'],1463)
        self.assertEqual((summary['cross_contract_labels'],summary['internal_matches']),(412,0))
        owners = summary['owners_per_label']
        self.assertEqual((sum(owners.values()),owners['1']),(1463,714))
        self.assertEqual(sum(int(k)*v for k,v in owners.items()),sum(r['labels'] for r in rows))
        self.assertEqual(summary['exported']['distinct']['label'],73)
        self.assertEqual(set(summary['contacts']),{x.sem.key(v) for v in summary['contacts'].values()})
        self.assertEqual({v for r in rows for flag in ('direct','inbound','outbound')
                          for v in r[flag].values()},set(summary['contacts']))
        with self.assertRaises(ValueError):
            x.previous(x.V.directory/'edges.jsonl')

    @unittest.skipUnless(os.environ.get('PB_IV') and os.environ.get('PB_CODEC'),'Icarus and vocabulary required')
    def test_bound_exports(self):
        encode = x.sem.chatml(Path(os.environ['PB_CODEC']))
        prefix = Path(os.environ['PB_IV'])
        result = []
        for module,template in [(x.stream_product,'stream-ownership-1'),(x.manufacturing,'production-test-v1')]:
            rows = module.examples(encode,prefix)
            x.authorize(rows,template)
            result.extend(rows)
        self.assertEqual(x.stream_product.stats(result),x.published()[0]['exported'])
