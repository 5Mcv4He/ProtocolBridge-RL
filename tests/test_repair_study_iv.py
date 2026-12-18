from unittest import TestCase

from research.phase_iv import budget,episode,rework


class RealStarts(TestCase):
    def test_parent_link_and_observable_groups(self):
        for name,n in [('stereo',29),('scan',31),('pixel',38),('page',33)]:
            path = budget.ROOT/(name+'-repair-starts.json')
            rows = budget.v.read(path)
            self.assertEqual(len(list(rework.validate(name+'-budget',rows))),n)
            slots = list(budget.order(name+'-repair'))
            self.assertEqual(len(slots),4*n)
            for i in range(0,len(slots),4):
                block = slots[i:i+4]
                self.assertEqual({s['arm'] for s in block},set('ABCD'))
                self.assertEqual(len({s['condition'] for s in block}),1)
            rows[0]['initial'] = '0'*64
            with self.assertRaises(ValueError):
                list(rework.validate(name+'-budget',rows))

    def test_false_receipt(self):
        for row,d in budget.records('stereo-repair'):
            if row['arm']=='A':
                continue
            for action in d['trace']:
                if 'public_sample' in action['observation'] and action['observation_delivered']:
                    action['observation']['public_sample']['index'] += 1
                    with self.assertRaises(ValueError):
                        episode.replay(d)
                    return
        self.fail('No delivered diagnostic')
