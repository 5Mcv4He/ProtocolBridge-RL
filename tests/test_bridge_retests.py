import json
from pathlib import Path
import unittest
from collections import Counter

from research import bridge_idle as idle, bridge_idle_audit as audit
from research import bridge_history_probe as probe, bridge_observer
from research import cross_model_feedback as contrast

ROOT=probe.BASE


class IdleTests(unittest.TestCase):
    def test_sampling_on_either_side_of_acceptance(self):
        a='IDLE_A 00000000'
        w='IDLE_W 22222222 0'
        s='IDLE_SETUP 1 000 fffffffc dddddddd f 00 00000000 22222222 0'
        r='IDLE_R 00000008\nIDLE_SETUP 0 000 00 00 0 fffffff4 00000008 xx 0'
        for offer in ([a,w],[w,a]):
            rows=offer+[s,r]
            n,m,e=audit.inspect('\n'.join(rows))
            self.assertEqual((n,m,e),({'writes':1,'reads':1},{0},{}))
            mismatch=s.replace('22222222 0','dddddddd 0')
            self.assertEqual(audit.inspect('\n'.join(offer+[mismatch]))[2],{'data':1})
        for broken in ([a,s],[a,a,w,s],[a,w,'IDLE_RESET',s],
                       [w,a,s.replace('dddddddd','22222222')],[a,w,s.replace('1 000 ','1 001 ')]):
            with self.assertRaises(ValueError):
                audit.inspect('\n'.join(broken))

    def test_control_only_changed_the_bench(self):
        text=Path('verifier/v3/tb.sv').read_text()
        challenged=idle.instrument(text)
        self.assertEqual(challenged.count('IDLE_SETUP'),1)
        for name,(ch,_,_) in idle.FIELDS.items():
            self.assertIn(f'assign s_{name}=s_{ch}valid ? axi_if.master_if[0].{name}',challenged)
        with self.assertRaises(ValueError):
            idle.instrument(challenged)

    def test_old_witness_and_new_logs(self):
        record=idle.read(ROOT/'idle-replay.json')
        self.assertEqual(record['plan'],idle.plan())
        self.assertEqual(record['observer'],idle.sha(audit.__file__))
        self.assertEqual(record['builder'],idle.sha(idle.__file__))
        prior=idle.read(idle.OLD)['jobs'][0]
        self.assertEqual(prior['reward'],1)
        self.assertEqual(record['jobs']['strobe']['source'],prior['source_sha256'])
        self.assertEqual(record['jobs']['reference']['cross']['observed'],576)
        for key,r in record['jobs'].items():
            self.assertEqual(r['reward'],int(key=='reference'))
            self.assertEqual(r['source'],record['plan']['candidates'][key])
            self.assertEqual(r['violations'],{} if key=='reference' else
                             {'data' if key=='address_first_zero' else key:1})

    def test_public_arms(self):
        receipt=idle.read(ROOT/'feedback-replay.json')
        self.assertEqual(receipt['source'],idle.sha(contrast.__file__))
        groups=Counter()
        rows=[]
        for run in receipt['runs'].values():
            groups[run['task'],run['arm']]+=1
            for o in run['observations']:
                self.assertEqual(o['plain']!=o['enriched'],o['changes_next_request'])
                self.assertEqual(o['historical_hint'],run['arm']!='category' and o['changes_next_request'])
                rows.append(o)
        self.assertEqual(len(groups),12)
        self.assertEqual(sum(o['historical_delivery'] and o['historical_hint'] for o in rows),26)
        self.assertEqual(len(rows),58)
        self.assertEqual(sum(o['changes_next_request'] for o in rows),56)
        self.assertEqual(Counter(o['status'] for o in rows if not o['changes_next_request']),
                         {'PASS':1,'INVALID':1})

    def test_no_historical_cost_imputation(self):
        import csv
        with (ROOT/'historical-load.csv').open() as f:
            rows=list(csv.DictReader(f))
        with (ROOT/'coverage.csv').open() as f:
            counts={r['condition']:int(r['same_spec_and_start']) for r in csv.DictReader(f)
                    if r['scope']=='bound'}
        slots=[json.loads(s) for s in (ROOT/'registry/matrix.jsonl').read_text().splitlines()]
        self.assertEqual([x['condition'] for x in rows], list(dict.fromkeys(s['condition'] for s in slots)))
        historical=[json.loads(s) for s in (ROOT/'registry/history.jsonl').read_text().splitlines()]
        seen=[]
        for entry in rows:
            num=int(entry['records'])
            self.assertEqual(counts[entry['condition']],num)
            lines=[int(s) for s in entry['source_lines'].split()]
            self.assertEqual(num,len(lines))
            for line in lines:
                self.assertEqual(historical[line-1]['task'],entry['task'])
            seen.extend(lines)
            for k in ('tokens','seconds'):
                self.assertEqual(int(entry[k+'_observed']),num)
                if num:
                    self.assertLessEqual(float(entry[k+'_min']),float(entry[k+'_median']))
                    self.assertLessEqual(float(entry[k+'_median']),float(entry[k+'_max']))
                else:
                    self.assertEqual(entry[k+'_median'],'')
        self.assertEqual(len(seen),211)
        self.assertEqual(len(set(seen)),211)

    def test_history_probe(self):
        from research.bridge_retest_report import audit as report
        result=report()
        self.assertEqual(result['rollouts_added'],0)
        self.assertEqual(result['counts']['old_pass'],{'no_violation_in_slice':10})
        self.assertEqual(result['counts']['old_fail'],
                         {'acceptance_bound':5,'no_violation_in_slice':2,'reset_outputs':1,
                          'orphan_apb':1,'lost_access':1,'duplicate':1})
        missing={k for k,r in result['records'].items() if r['historical']!='pass'
                 and r['new_observation']=='no_violation_in_slice'}
        self.assertEqual(missing,{'29','34'})
        obs=idle.read(ROOT/'sequence-observations.json')['results']
        self.assertEqual(obs['address_first_zero']['transaction'],32)
        self.assertEqual(obs['14']['cycle'],12)
        self.assertEqual(obs['14']['first_violation'],'orphan_apb')

    def test_no_timeout_reward(self):
        line='C 0 1 0 0x 00000000 0x 00000000 0 0x 00000000 xx0x x x x 0 0 0 x0 xx x0 xx x'
        result=bridge_observer.replay(line+'\nWATCHDOG')
        self.assertIsNone(result['first_violation'])
        self.assertTrue(result['unresolved'])
        for broken in (line,line+'\nCAPTURE_DONE',line+'\n'+line+'\nWATCHDOG'):
            with self.assertRaises(ValueError):
                bridge_observer.replay(broken)


class RepairTests(unittest.TestCase):
    def test_starter_is_the_public_failed_submission(self):
        from tempfile import TemporaryDirectory
        from research import bridge_patch_review as review
        with TemporaryDirectory() as d:
            root=Path(d)/'visible'
            review.write_inputs(root)
            self.assertEqual({p.name for p in root.iterdir()},{'spec.md','bridge.sv'})
            self.assertEqual((root/'bridge.sv').read_bytes(),review.source())
            self.assertTrue((root/'spec.md').read_bytes().endswith(Path('tasks/axil_to_apb4_001/spec.md').read_bytes()))
            with self.assertRaises(FileExistsError):
                review.write_inputs(root)

    def test_no_grading_arbitrary_rtl(self):
        from research import bridge_patch_review as review
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        grader=review.patch.Patch.__new__(review.patch.Patch)
        raw=review.source()
        grader.valid=set(dict(review.patch.variants(raw)).values())
        grader.seeds={'terminal':1}
        self.assertEqual(len(grader.valid),16)
        with TemporaryDirectory() as d, patch.object(review.patch,'pins',side_effect=AssertionError):
            p=Path(d)/'bridge.sv'
            for data in (raw+b'\n',raw[:-1],b'module bridge; endmodule'):
                p.write_bytes(data)
                r=grader.score(p,p.parent,'terminal',True)
                self.assertIsNone(r['reward'])
                self.assertFalse(r['verification_complete'])

    def test_same_failure_conditional_feedback(self):
        from research import cross_model_fifo_arm as arm
        from research.cross_model_v1 import feedback
        r=idle.read(ROOT/'order-arm.json')
        self.assertEqual(r['source'],idle.sha(arm.__file__))
        self.assertEqual(r['inputs'],idle.sha(ROOT/'feedback-analysis.json'))
        old=idle.read(ROOT/'feedback-analysis.json')['results']
        for key,items in old.items():
            for e in items:
                result=r['tests'][key+'-'+str(e['action'])]
                self.assertEqual(result['source'],e['offline_only']['source_sha256'])
                self.assertEqual(result['public'],e['public_receipt'])
                self.assertNotEqual(result['plain'],result['enriched'])
        self.assertEqual(len(r['tests']),8)
        for role in ('terminal','heldout'):
            with self.assertRaises(ValueError):
                feedback.hint(b'[]',dict(evaluation_role=role))

    def test_rejection_hint_does_not_move_to_next_edit(self):
        from tempfile import TemporaryDirectory
        from hashlib import sha256
        from research import cross_model_fifo_arm as arm
        from research.cross_model_v1 import feedback
        with TemporaryDirectory() as d:
            p=Path(d)
            rows=idle.read(arm.repair.PARENT/'workspace/tests.json')
            raw=json.dumps(rows[::-1])
            (p/'tests.json').write_text(raw)
            (p/'spec.md').write_text('Reduction')
            def grade(src,dest,role):
                return dict(source_sha256=sha256(raw.encode()).hexdigest(),evaluation_role=role,goal='detect',
                        schema='fifo-subsequence-scope-v2',grader_sha256=idle.sha(feedback.scope_v2.__file__),
                        category='invalid_submission',reward=None,verification_complete=False)
            s=arm.Explained(dict(task_id=arm.repair.KEY,deliverable='tests.json'),p,p/'session',grade,20,1)
            for file in ('spec.md','tests.json'):
                s.handle(dict(tool='read',file=file))
            msg=s.handle(dict(tool='test'))
            self.assertIn('first_unmatched_row',msg['input_check'])
            self.assertNotIn('input_check',s.handle(dict(tool='edit',content='[]')))
            self.assertNotIn('input_check',s.handle(dict(tool='test')))
            self.assertNotIn('input_check',s.handle(dict(tool='submit')))

    def test_order_only_probe(self):
        from research import bridge_repeat
        text=bridge_repeat.design().decode()
        self.assertEqual(text.replace(bridge_repeat.AFTER,bridge_repeat.BEFORE),probe.TB.read_text())
        for label in bridge_repeat.INTERVENTIONS:
            with self.assertRaises(ValueError):
                bridge_repeat.intervention(label,b'unknown')

    def test_timeout_cannot_stand_for_wait_violation(self):
        from research.bridge_repeat import inspect
        def log(n):
            return '\n'.join('C 0 %d 1 10 81000000 00 0 0 00 0 0000 0 0 0 0 0 0 00 00 00 00 0'%k
                              for k in range(1,n+1))+'\nWATCHDOG'
        with self.assertRaises(ValueError):
            inspect(log(16))
        proof=inspect(log(17))
        self.assertEqual((proof['first_violation'],proof['cycle'],proof['channel']),('acceptance_bound',17,'AW'))

    def test_functional_and_exclusion_controls(self):
        from research import bridge_patch_review
        result=bridge_patch_review.verify()
        self.assertEqual(result['builds'],22)
        self.assertEqual(result['model_starts'],0)
        self.assertEqual(result['counts'],
                         {'pass':1,'orphan_apb':2,'lost_access':4,'invalid_phase':5,'access_stability':4})

    def test_two_archived_direction_faults(self):
        from research import bridge_repeat as repeat
        from hashlib import sha256
        record=idle.read(ROOT/'repeat-observations.json')
        self.assertEqual(record['prior'],idle.sha(ROOT/'sequence-observations.json'))
        self.assertEqual(record['observer'],idle.sha(repeat.__file__))
        self.assertEqual(record['bench'],sha256(repeat.design()).hexdigest())
        trials=record['results']
        prior=idle.read(ROOT/'sequence-observations.json')['results']
        self.assertEqual(len({r['archive'] for r in trials.values()}),6)
        for k,r in trials.items():
            self.assertEqual(r['parent'],prior[k.split('-')[0]]['source'])
            self.assertEqual((r['compile_exit'],r['simulation_exit']),(0,0))
            if k not in ('29','34'):
                self.assertEqual((r['first_violation'],r['end'],r['writes'],r['reads']),
                                 (None,'CAPTURE_DONE',48,48))
        for k,tag,stage,cycle in [('29','r04-test_diagnostic','acceptance_bound',52),
                                  ('34','r06-spec_only','setup_bound',75)]:
            folder=Path('experiments/batch-study-001/text-v2-independent')/tag/'submission'
            history=idle.read(folder/'grade/result.json')
            raw=(folder/'bridge.sv').read_bytes()
            self.assertEqual(history['failed_case'],'write_accumulate')
            self.assertEqual(sha256(raw).hexdigest(),history['source_sha256'])
            self.assertEqual(history['source_sha256'],trials[k]['source'])
            self.assertEqual(trials[k+'-edited']['source'],sha256(repeat.intervention(k,raw)).hexdigest())
            row=trials[k]
            self.assertEqual((row['first_violation'],row['cycle'],row['request']),(stage,cycle,1))
            self.assertEqual(row['cycle']-row['first'],16)
            self.assertLess(row['cycle'],row['cycles'])
