"""Check prospective overlap, selector binding, and real previously correct outputs."""
import os
from pathlib import Path
from unittest import TestCase,skipUnless

from research.phase_iv import allocation,budget,diagnosis


class Protection(TestCase):
    def test_union(self):
        for label,size in zip(allocation.SEEDS,[123,126,108],strict=True):
            cases = list(budget.order(label+'-local'))
            self.assertEqual(len(cases),size)
            self.assertEqual({s['arm'] for s in cases},set('BCE'))
            self.assertNotIn('design',{s['origin'] for s in cases})
            for policy in ('coverage','recovery','low_tokens'):
                group = [s for s in cases if policy in s['policies']]
                self.assertEqual(len(group),54)
                self.assertEqual(len({s['condition'] for s in group}),18)
            self.assertTrue(any(len(s['policies'])>1 for s in cases))

    @skipUnless(os.environ.get('PB_IV'),'Set PB_IV to an Icarus prefix')
    def test_new_damage(self):
        iv = Path(os.environ['PB_IV'])
        for label in allocation.SEEDS:
            family = budget.STUDIES[label+'-budget'][0]
            slot = next(s for s in allocation.allocation(label) if s['arm']=='E')
            c = family.inventory()[slot['task']]
            program = (lambda k:family.c.program(c,k)) if label=='stereo' else c.program
            start = program(slot['origin'])
            self.assertIsNone(allocation.location(slot,start,start,iv))
            alt = next(program(k) for k in family.c.FAULTS
                       if k!=slot['origin'] and allocation.location(slot,start,program(k),iv))
            item = diagnosis.report(slot,start,alt,iv)
            self.assertGreater(item['mismatched_output_bits_vs_initial']['broken'],0)
            loc = item.pop('first_new_damage_vs_initial')
            base = diagnosis.report(dict(slot,arm='C'),start,alt,iv)
            self.assertEqual(base,item)
            if label=='stereo':
                self.assertTrue(loc['newly_wrong_outputs'])
            else:
                first,second = [diagnosis.edge.capture(slot['kind'],c,x,iv) for x in (start,alt)]
                mask = int(loc['newly_wrong_mask'],2)<<(loc['edge']*first.width)
                self.assertGreater(mask,0)
                self.assertEqual(mask&first.wrong,0)
                self.assertEqual(mask&second.wrong,mask)
