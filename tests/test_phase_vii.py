"""Controls for the Phase VII measurement and evidence boundaries."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_vii import archive
from research.phase_vii.assessment import compare
from research.phase_vii.atlas import expected_pass
from research.phase_vii.binding import bind
from research.phase_vii.intervention import Probe, decode
from research.phase_vii.legal import scenario, vectors, effects
from research.phase_vii.serial import material
from research.phase_vii.preservation import turnover
from research.phase_vii.stress import schedules
from task_families.scan_shadow.design import Target


class Controls(unittest.TestCase):
    def test_content_addressed_projection(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            path = root/'demo.ndjson.gz'
            archive.save(path,[{'sample':3}])
            archive.seal(root)
            self.assertEqual(list(archive.load('demo',root)),[{'sample':3}])
            with self.assertRaises(ValueError):
                archive.save(path,[])
            path.write_bytes(path.read_bytes()+b'!')
            with self.assertRaises(ValueError):
                list(archive.load('demo',root))

    def test_schedule(self):
        sig = ([('a',1),('b',3)],[('out',1)])
        self.assertEqual(decode(sig,1),{'a':1,'b':7})
        data = list(schedules(sig))
        self.assertEqual(len(data),192)
        self.assertEqual(len({tuple(w[:3]) for k,w in data if k=='legacy'}),64)
        self.assertTrue(all(len(w)==12 and all(0<=x<16 for x in w) for k,w in data))

    def test_counterfactual(self):
        panel = [dict(task='probe',split='fit',hit=[1],miss=[3],pair=[2,8],same=10)]
        data = bind(panel)['train']
        self.assertCountEqual(data['binding'],data['randomized'])
        a,b,c,d = data['binding']
        self.assertEqual(a['truth'],0)
        self.assertEqual(d['truth'],1)
        self.assertIn('A=002 B=008',a['text'])
        self.assertIn('B=002 A=008',d['text'])
        self.assertEqual(a['text'].split('Measured:')[1],d['text'].split('Measured:')[1])

    def test_legal_host_priority(self):
        host = Target(True,True,False)
        scan = Target(False,True,False)
        for collision in (0,1):
            args = (collision,0,1,1,1,0,0)
            a,b = [list(scenario(c,args)) for c in (host,scan)]
            self.assertEqual(a[:-1],b[:-1])
            self.assertEqual(a[-1][0],b[-1][0])
            self.assertEqual(a[-1][1] != b[-1][1],bool(collision))
        self.assertEqual(len(effects([64])['collision']),1)
        for fn in [material,vectors]:
            _,mem,values,labels = fn(host)
            self.assertEqual(len(values),len(mem.splitlines()))
            self.assertEqual(len(values),len(labels))
            self.assertLessEqual(len(values),2048)

    def test_witness_is_a_different_task(self):
        a,b = ['0']*84,['0']*84
        b[2]='1'
        job = Probe('','',[],kind='witness')
        for src,reward in [('[2]',1),('[3]',0),('[2,2]',0),('[false]',None),('[]',None)]:
            result = job._grade(src,lambda:(a,b))
            self.assertEqual(result[0],reward)
            self.assertNotIn('predict',result[2])
        job.kind='base'
        self.assertEqual(job._grade('[2]',lambda:(a,b))[0],None)
        self.assertEqual(job._grade('[[2],0,0]',lambda:(a,b))[0],0)

    def test_denominators(self):
        records=[{'reward':x} for x in (1,0,None)]
        self.assertAlmostEqual(expected_pass(records,1),1/3)
        self.assertEqual(expected_pass(records,3),1)
        self.assertIsNone(expected_pass(records,5))
        with self.assertRaises(ValueError):
            compare({'t':True},{'other':True})
        self.assertEqual(compare({'a':True},{'a':False})['losses'],1)
        diff = turnover({1,2},{2,3})
        self.assertTrue(diff['first_removed'] and diff['moved'])
        self.assertEqual(diff['before'],diff['after'])
