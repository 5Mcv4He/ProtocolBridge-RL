import os
import unittest
from research.phase_viii import access, notation, protection, receipts, tasks


class Consumer(unittest.TestCase):
    def test_boundary(self):
        items = list(access.messages('rarepatch'))
        self.assertEqual(len(items),32)
        self.assertEqual(len({r['id'] for r in items}),32)
        self.assertEqual(set(items[0]),{'id','messages'})
        self.assertTrue(all(len(r['messages'])==2 and len(r['id'])==64 for r in items))
        with self.assertRaises(ValueError):
            access.score('rarepatch',list(reversed([dict(text='',id=r['id']) for r in items])))
        with self.assertRaises(ValueError):
            access.score('rarepatch',[])

    def test_compiler_abstains(self):
        for key in ('newnatural','rarenatural'):
            self.assertTrue(all(not notation.translate(q['messages'][1]['content'])
                                for q in access.messages(key)))

    def test_retains_before_proposal(self):
        t=tasks.cases('dev')[0]
        text,choice,tried=protection.choose(t['draft'],t['names'],'',lambda _:True,True)
        self.assertEqual((text,choice,len(tried)),(t['draft'],'dd',1))
        text,choice,tried=protection.choose(t['draft'],t['names'],'',lambda _:False,True)
        self.assertEqual((text,choice,len(tried)),(t['draft'],'fallback',1))

    @unittest.skipUnless(os.environ.get('IV'),'Icarus required')
    def test_replay(self):
        if not (receipts.OUT/'pins.json').exists():
            self.skipTest('Requires release')
        answers=access.recover('rareb','712-varied')
        result=access.score('rareb',answers)
        self.assertEqual(result['summary']['n'],32)
        r,=[r for r in receipts.load('rareb',receipts.OUT) if r['run']=='rareb-712-varied']
        self.assertEqual([v['answer'] for v in result['rows']],[v['answer'] for v in r['grade']['rows']])
        self.assertEqual(result['summary']['strict'],sum(x['strict'] for x in r['grade']['rows']))
