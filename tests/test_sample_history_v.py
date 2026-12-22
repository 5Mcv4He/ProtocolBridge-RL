from itertools import product
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_iv6.coverage import read, digest
from research.phase_v import diagnostic, sample_entry, sample_data, public_probe, sample_gate, screen_gate
from task_families.sample_history import design, score, screen, timebase, decimator, retention


class SampleControls(unittest.TestCase):
    def test_tables(self):
        found = list(sample_gate.tables())
        self.assertEqual(found, list(read(sample_entry.DATA/'tables.jsonl')))
        self.assertEqual(sum(s['transitions'] for r in found for s in r['modes'].values()),13568)
        self.assertEqual([r['first_difference'] for r in found],[7,4,15])

    def test_history(self):
        self.assertEqual(timebase.step('discard',63,(0,1,3)),(3,(1,0,3)))
        self.assertEqual(timebase.step('discard',63,(0,1,5)),(63,(0,1,63)))
        self.assertEqual(timebase.step('resync',63,(0,1,5)),(5,(0,1,5)))
        for policy, expected in [('even',14),('away',13)]:
            self.assertEqual(decimator.step(policy,-2,(0,1,0)),(None,(1,expected,0)))
        self.assertEqual(decimator.step('even',6,(0,1,0)),(None,(1,7,1)))
        self.assertEqual(decimator.step('even',-5,(0,1,3)),(None,(1,8,0)))
        for policy, saved in [('before',1),('after',2)]:
            x = (0,0,1)
            for row in [(0,1,1,1,2),retention.DROP,retention.IDLE,retention.DROP,
                        retention.IDLE,retention.IDLE,retention.IDLE]:
                x,y = retention.step(policy,x,row)
            self.assertEqual(y,(0,0,saved))

    def test_no_unobserved_bit(self):
        for p in design.objects():
            if not p.observer:
                continue
            lines = score.material(p,'terminal')[1].splitlines()
            n = sum(w for w,_ in p.outputs)
            width = sum(w for w,_ in p.inputs)
            size = sum(1 for _ in score.drivers(p.device,p.mode,'terminal'))
            masks = set()
            for a,b in zip(lines[:size],lines[-size:],strict=True):
                self.assertEqual(a[:width],b[:width])
                mask = int(a[width:-1],2)^int(b[width:-1],2)
                self.assertEqual((a[-1],b[-1]),('0',str(int(bool(mask)))))
                masks.add(mask)
            self.assertEqual(masks,{0}|{1<<i for i in range(n)})

    def test_reachable_impossibility_and_search(self):
        self.assertEqual(screen.shortest(timebase,'full_screen'),(None,0,21))
        for job in screen.objects():
            d, goal = job.device, job.goal
            words,n,_ = screen.shortest(d,goal)
            self.assertEqual(screen_gate.counts(d,goal,len(words)),[0]*(len(words)-1)+[n])
            if len(words)<=5:
                count = sum(screen.accept(goal, screen.differences(d,goal,seq))
                            for seq in product(range(5),repeat=len(words)))
                self.assertEqual(count,n)
            for raw in [b'[[false],[0,0,0,0,0,0]]', b'[[5],[0,0,0,0,0,0]]', b'[[],[]]', b'\xff']:
                with self.assertRaises(ValueError):
                    screen.parse(job,raw)

    def test_unique_and_linked(self):
        entries = diagnostic.register(samples=True)
        self.assertEqual(len(entries),78)
        with self.assertRaises(ValueError):
            diagnostic.register(samples=True,channels=True)
        self.assertEqual(len({e[2]['initial'] for e in entries.values()}),45)
        self.assertEqual(len({e[2]['spec'] for e in entries.values()}),18)
        e = next(iter(entries.values()))
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            e[0].bind(dict(e[2],verifier='wrong'),Path(tmp)/'task')

    @unittest.skipUnless(os.environ.get('PB_IV'), 'Icarus required')
    def test_qualified_agent_and_evidence(self):
        prefix = Path(os.environ['PB_IV'])
        entries = diagnostic.register(samples=True)
        for stem in ('sample','screen'):
            entry = next(e for e in entries.values() if e[0].stem==stem and e[2]['origin'] in ('shared','draft'))
            cfg, file = entry[1]['config'], entry[1]['file']
            def exchange(step,body,timeout):
                if step==1:
                    return public_probe.scripted(step,[('read',dict(file='spec.md')),
                         ('read',dict(file=file)),('test',{})])
                self.assertEqual(json.loads(body['messages'][-1]['content'])['status'],'FAIL')
                return public_probe.scripted(step,[('edit',dict(file=file,content=sample_data.reference(entry[-1]))),
                                                    ('test',{}),('submit',{})])
            with TemporaryDirectory() as tmp:
                out = Path(tmp)/'run'
                result = diagnostic.interact(cfg,out,exchange,prefix,panel='samples')
                self.assertEqual((result['reward'],result['heldout'],result['tokens']),(1,1,None))
                self.assertEqual(result, diagnostic.audit(cfg,out,prefix,expected=result['evidence'],samples=True))
                (out/'input'/file).write_bytes(b'')
                with self.assertRaises(ValueError):
                    diagnostic.audit(cfg,out,prefix,expected=result['evidence'],samples=True)

    def test_feedback_scope(self):
        from task_families.sample_history import common, status
        entries = diagnostic.register(common=True)
        self.assertEqual(len(entries),96)
        for bank in {x[0] for x in entries.values()}:
            self.assertEqual([digest(p) for p in bank.receipts()],[bank.opened,bank.industrial])
        for job in design.objects():
            other = next(x for x in design.objects() if x.device==job.device and
                         x.observer==job.observer and x.mode!=job.mode)
            for probe in ([common,status] if job.device==timebase else [common]):
                self.assertEqual(probe.public(job),probe.public(other))
                self.assertEqual(probe.public(job)[2],score.material(job,'public')[2])
                for role in ('terminal','heldout'):
                    self.assertEqual(probe.material(job,role),score.material(job,role))
        with self.assertRaises(ValueError):
            status.public(next(j for j in design.objects() if j.device==retention))

    def test_selection_evidence(self):
        from research.phase_v import sample_report as report
        result = report.report()
        self.assertEqual(result,list(read(sample_entry.DATA/'summary.jsonl'))[0])
        a,b,c = [row['results']['rtl'] for row in result['offline']]
        self.assertEqual([(r['rows'],r['first'],r['chosen']) for r in (a,b,c)],
                         [(72,42,72),(72,42,42),(24,14,14)])
        with TemporaryDirectory() as tmp:
            bad = Path(tmp)/'bad.jsonl'
            files = [report.DATA/(name+'.jsonl') for name in report.FILES]
            bad.write_bytes(files[0].read_bytes()*2)
            with self.assertRaises(ValueError):
                list(report.compare([bad,*files[1:]]))

    def test_program_population(self):
        from research.phase_v import sample_portfolio as selection
        chosen = list(selection.portfolio())
        self.assertEqual(chosen,list(read(sample_entry.DATA/'portfolio.jsonl')))
        self.assertEqual([len(c['representatives']) for c in chosen],[1,5,3,24,1,2])
        self.assertEqual([c['multiplicity'] for c in chosen[-1]['representatives']],[16384]*2)
        with TemporaryDirectory() as tmp:
            bad = Path(tmp)/'invalid'
            bad.write_bytes((sample_entry.DATA/'language.jsonl').read_bytes()[:-1])
            with self.assertRaises(ValueError):
                list(selection.portfolio(bad))
