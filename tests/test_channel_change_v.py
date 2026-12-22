import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import read
from research.phase_v import (channel_change, channel_release, channel_pairs, diagnostic,
                              public_probe, snapshots, stereo_selection,
                              stereo_data, symbolic, symbolic_replay)
from research.phase_v.stereo_entry import BANK, gate, DATA
from task_families.framed_capture import isolation as study, isolation_grade


class ChannelReview(unittest.TestCase):
    def setUp(self):
        self.prefix = Path(os.environ['PB_IV']) if 'PB_IV' in os.environ else None

    def test_driver_space(self):
        self.assertEqual(list(gate.coverage()),list(read(DATA/'coverage.jsonl')))
        answers = [set(study.solutions(j)) for j in study.objects()]
        self.assertEqual((sum(map(len,answers)),len(set.union(*answers))),(32,32))
        for w in study.programs():
            self.assertEqual(study.partition(w),study.arithmetic(w))
        for job in study.objects():
            self.assertNotEqual(isolation_grade.diagnose(job,(9,9,9,9,0)),'pass')
        self.assertEqual(study.partition((8,8,8,9,3)),study.Job('both','both'))
        self.assertEqual(study.partition((8,8,8,9,2)),study.Job('both','write'))
        self.assertEqual(study.partition((8,8,8,9,1)),study.Job('write','both'))
        for raw in (b'[8,8,8,9,true]',b'[8,8,8,9,0.0]',b'[8,8,8,9,8]',b'{}',b'[]',
                    b'[7,9,10,9,0]',b'[8,8,8,9,3]'+b' '*128,b'\xff'):
            self.assertIsNone(isolation_grade.parse(raw))

    def test_no_spec(self):
        records = list(read(DATA/'choices.jsonl'))
        self.assertEqual(stereo_selection.results(records),[2,4,6,8])
        with self.assertRaises(ValueError):
            stereo_selection.results(records[:-1])
        self.assertEqual(len(list(BANK.catalog())),18)
        self.assertEqual(len(diagnostic.register(channels=True)),124)
        with self.assertRaises(ValueError):
            diagnostic.register(stereo=True,responses=True)

    def test_correction(self):
        old = snapshots.BOUNDARIES.validate()[1]['overall']
        info,stats = snapshots.CHANNELS.validate()
        r = stats['overall']
        self.assertEqual(len(info['changes']),11)
        self.assertEqual((old['success']-r['success'],old['repairs']-r['repairs']),(11,5))
        self.assertEqual(r['launches'],r['success']+r['failed']+r['null'])
        self.assertEqual(stats['axes']['study_role']['standard']['success'],307)
        records = channel_release.records('changes')
        self.assertEqual(sum(x['status']=='counterexample' and x.get('prior')==1 for x in records),11)
        with self.assertRaises(ValueError):
            channel_release.standard([])
        self.assertEqual(sum(x['updated'] for x in channel_pairs.transitions()),16)

    def test_partial_left(self):
        name = 'stereo_mailbox_direct_drop_loss_design_v1'
        d = channel_change.targets()[name][1]
        pairs = list(channel_change.arithmetic(d,[0]*15+[1],None))
        self.assertTrue(all(y==(0,0,0,0) for x,y in pairs))
        self.assertEqual(list(channel_change.arithmetic(d,[0]*8+[1]*8,None))[16][1][-1],1)
        x = next(x for x in symbolic.panel() if x.key==channel_change.TRIAL)
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/'target.sv'
            for code,expected in [(x.text,0),(channel_change.repaired(x.text),1)]:
                src.write_text(code)
                source = channel_release.digest(src)
                r = channel_release.additional(name,src,dict(source=source,category='pass',reward=1),self.prefix)
                self.assertEqual(r['reward'],expected)
                with self.assertRaises(ValueError):
                    channel_release.additional(name,src,dict(source='changed',category='pass',reward=1),self.prefix)
                self.assertEqual(channel_release.additional(name,src,dict(reward=0),self.prefix),dict(reward=0))
        self.assertEqual(symbolic_replay.check(x,['100000']+['010000']*15+['011000'],self.prefix)['index'],16)

    def test_witness_integrity(self):
        status = 'SAT solving finished - model found:\nSAT proof finished - model found: FAIL!\n'
        pins = '1 \\stimulus 1 1 10\n1 \\mismatch 1 1 1'
        self.assertEqual(symbolic.decode(status+pins,2,1)['indices'],[0])
        for text in [status,status+pins+'\n'+pins,status+pins.replace('10','01'),pins]:
            with self.assertRaises(ValueError):
                symbolic.decode(text,2,1)
        with self.assertRaises(ValueError):
            symbolic_replay.unpack([(1,'rst')],'x')

    def test_control_session(self):
        entry = next(iter(diagnostic.register(stereo=True).values()))
        cfg,job = entry[1]['config'],entry[-1]
        def exchange(step,body,timeout):
            if step==1:
                return public_probe.scripted(step,[('read',dict(file='spec.md')),('read',dict(file=BANK.filename)),
                    ('edit',dict(file=BANK.filename,content=job.source('debug'))),('test',{})])
            self.assertIn('insufficient_detection',body['messages'][-1]['content'])
            return public_probe.scripted(step,[('edit',dict(file=BANK.filename,
                content=study.encode(study.solutions(job)[0]))),('submit',{})])
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'run'
            r = diagnostic.interact(cfg,out,exchange,self.prefix,panel='stereo')
            self.assertEqual(r['reward'],1)
            self.assertEqual(diagnostic.first_score(cfg,out,self.prefix,stereo=True,
                             expected=r['evidence'])['first']['terminal']['reward'],0)
            (out/'input'/'spec.md').write_text('edited')
            with self.assertRaises(ValueError):
                diagnostic.audit(cfg,out,self.prefix,stereo=True,expected=r['evidence'])

    @unittest.skipUnless(os.environ.get('PB_CODEC'),'pinned tokenizer required')
    def test_quarantine(self):
        rows = stereo_data.examples(Path(os.environ['PB_CODEC']),self.prefix)
        stereo_data.authorize(rows)
        self.assertEqual(len({r['behavior'] for r in rows}),9)
        self.assertTrue(all(r['partition']=='diagnostic' for r in rows))
        with self.assertRaises(ValueError):
            stereo_data.authorize(rows[:-1])
