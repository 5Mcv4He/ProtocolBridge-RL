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
