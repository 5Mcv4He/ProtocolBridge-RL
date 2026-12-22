"""Independent published-table checks. No training runtime required."""
import csv
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'experiments/phase-t2'

def rows(name):
    with (ROOT/(name+'.csv')).open() as f:
        yield from csv.DictReader(f)

class PublishedEvidence(unittest.TestCase):
    def test_repairs(self):
        cases = {}
        invalid = Counter()
        for x in rows('cases'):
            key = x['run'], x['group'], x['side'], x['form']
            self.assertNotIn(key,cases)
            cases[key] = x['reward']=='1'
            if not x['reward']:
                invalid[x['run'],x['form']] += 1
        failures = Counter()
        for x in rows('failures'):
            failures[x['run'],x['form']] += int(x['n'])
        self.assertEqual(invalid,failures)
        both = Counter()
        multi = Counter()
        sizes = Counter()
        for x in rows('pairs'):
            run,group,form = x['run'],x['group'],x['form']
            passed = all(cases[run,group,side,form] for side in '01')
            self.assertEqual(int(x['both']),int(passed))
            if form=='paired' and run.startswith('locked-'):
                sizes[run]+=1
                arm=run[7:-2]
                both[arm]+=int(passed)
                multi[arm]+=sum(all(cases[run,group,side,f] for f in ('paired','local','foreign')) for side in '01')
        self.assertEqual(Counter(sizes.values()),{36:52})
        self.assertEqual([(both[k],multi[k])for k in ('local','pair','blend','chosen','dpo','strict','dense')],
                         [(0,2),(3,2),(9,8),(8,4),(10,4),(8,5),(3,4)])

    def test_feedback(self):
        pairs=defaultdict(list)
        for x in rows('diagnosis'):
            if not x['run'].startswith('lab-locked-'):continue
            pairs[x['run'][:-2],x['run'][-2:],x['id'][:-1],x['mode']].append(int(x['strict']))
            self.assertEqual(int(x['calls']),int(x['mode']!='single'))
        self.assertEqual(len(pairs),27*72*4)
        for (arm,seed,task,mode),vals in pairs.items():
            self.assertEqual(len(vals),2)
            if mode in ('single','silent'):self.assertEqual(sum(vals),1)
            if mode=='real':
                self.assertEqual(sum(vals)+sum(pairs[arm,seed,task,'swapped']),2)
        for arm,val in [('terminal',216),('test',216),('evidence',216),('balanced',223),('warm',216)]:
            real=[v for (k,_,_,m),v in pairs.items()if k=='lab-locked-lab-'+arm and m=='real']
            self.assertEqual(sum(map(sum,real)),val)
            self.assertEqual(sum(map(all,real)),15 if arm=='balanced'else 0)

    def test_costs_and_identity(self):
        jobs={x['name']:x for x in rows('jobs')if not x['name'].startswith('smoke')}
        train={k:x for k,x in jobs.items()if x['steps']}
        states={x['name']:x for x in rows('states')if x['name']in train}
        self.assertEqual(len(states),81)
        self.assertEqual(sum(int(x['tokens'])for x in train.values()),4015543)
        self.assertEqual(sum(int(x['answers'])for x in train.values()),424282)
        steps=Counter()
        for x in rows('curves'):steps[x['run']]+=int(x['n'])
        for x in rows('updates'):steps[x['run']]+=int(float(x['delta_l2'])>0)
        for name,j in train.items():
            self.assertEqual(steps[name],int(j['steps']))
            self.assertEqual(steps[name],int(states[name]['step']))
            self.assertNotEqual(states[name]['initial_sha256'],states[name]['final'])
            if j['source']:self.assertEqual(states[name]['initial_sha256'],states[j['source']]['final'])
        for x in rows('openings'):
            j=jobs[x['name']]
            if j['source']in train:self.assertEqual(states[j['source']]['final'],x['policy'])
        self.assertEqual(sum(int(x['steps'])for x in train.values()if int(x['samples']or 0)),593)
        self.assertEqual(sum(int(x['n'])for x in rows('decisions')if not x['run'].startswith('smoke')),1920)
