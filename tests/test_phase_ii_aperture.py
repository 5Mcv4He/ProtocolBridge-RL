from collections import Counter
import unittest

from research.phase_ii import aperture as a, capabilities, dataset, screen


class WordEnds(unittest.TestCase):
    def test_contract(self):
        changed = set()
        for r,text,_ in a.targets():
            if not a.conflict(text):
                continue
            table = a.bounds(text)
            c = dict(task_id=r['task'],windows=[[x,y-x+1] for x,y in table],
                     purpose='pin level endpoint check')
            result = a.revise(text,c)
            self.assertEqual(a.windows(result),table)
            self.assertFalse(a.conflict(result))
            for x,y in table:
                self.assertIn(f'0x{y-3:08x}',result)
            c['windows'][0][1] += 4
            with self.assertRaises(ValueError):
                a.revise(text,c)
            changed.add(r['task'])
        self.assertEqual(len(changed),3)

    def test_plateau(self):
        result = a.reconcile()
        self.assertEqual(result['models'],68)
        obs = [r['by_mode'] for r in result['suspect']]
        self.assertEqual(len(obs),4)
        self.assertEqual(Counter(r['stable'] for r in obs),{'pass':3,'early':1})
        self.assertEqual([r['bubble'] for r in obs if 'bubble' in r],['pass'])

    def test_pause(self):
        rows = a.load()[0]
        held = [r for r in rows if screen.paused(r)]
        self.assertEqual(len(held),30)
        self.assertEqual(sum(r['reward']==1 for r in held),16)
        for r in held:
            reason,labels=dataset.usage(dict(r,quality_pause=screen.REASON),r)
            self.assertIn(screen.REASON,reason)
            self.assertNotIn('delivery_candidate',labels)
        picked=capabilities.select([r for r in rows if r['provider']=='deepseek'],'cost',80)
        self.assertFalse(any(map(screen.paused,picked)))
