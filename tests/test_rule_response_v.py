from collections import Counter
import unittest

from research.phase_iv6.coverage import read,digest
from research.phase_v import rule_response as rr,change_review as cr

FOLDER = rr.release.DATA/'results'


class RuleResponse(unittest.TestCase):
    def test_both_directions(self):
        self.assertEqual(rr.classify([[True,False],[False,True]],1),'neither')
        self.assertEqual(rr.classify([[False,True],[False,True]],0),'opposite')
        self.assertEqual(rr.classify([[False,True]],1),'own')
        with self.assertRaises(ValueError):
            rr.classify([[True,True]],0)

    def test_archived(self):
        rows = list(rr.consume.authenticated(FOLDER/'rule-response.jsonl',cr.PIN))
        tested = {t for p in rr.consume.authenticated(FOLDER/'observed-rules.jsonl',rr.OBSERVED)
                  for t,c in zip(p['trials'],p['contrast'],strict=True) if c is not None}
        self.assertEqual({r['trial'] for r in rows},tested)
        self.assertEqual(len(rows),557)
        self.assertEqual(Counter(r['classification'] for r in rows),dict(own=210,neither=341,opposite=6))
        for r in rows:
            self.assertEqual(len(r['checks']),1+int(r['observer']))
            self.assertEqual(rr.classify(r['checks'],r['side']),r['classification'])
            if r['reward']==1:
                self.assertEqual(r['classification'],'own')
            if r['classification']=='opposite':
                self.assertEqual(r['source'],r['opposite_grade']['source'])
        self.assertEqual(sum(r['opposite_grade']['reward'] for r in rows if r['opposite_grade']),4)

    def test_changes(self):
        path = FOLDER/'change-review.jsonl'
        self.assertEqual(digest(path),'35c1ef1e7d7a67a1123d96cadae597fb87c0596ed26a505f0548661902e8bb91')
        rows = list(read(path))
        self.assertEqual(len({r['problem'] for r in rows}),12)
        self.assertEqual(sum(r['starter_reward'] for r in rows),4)
        for a,b in zip(rows[::2],rows[1::2],strict=True):
            self.assertNotEqual(a['spec'],b['spec'])
            for k in ('parents','initial','parent_group'):
                self.assertEqual(a[k],b[k])
            for r in a,b:
                self.assertEqual(r['partition'],'diagnostic')
                self.assertEqual([c['reward'] for c in r['controls']],[r['starter_reward'],1,0])

    def test_industry(self):
        path = FOLDER/'response-vcs.jsonl'
        self.assertEqual(digest(path),'51220409216717105e89cdd7fa6e73b3c3d42e96b69e6ced86ba1efb273b77ea')
        rows = list(read(path))
        source = {x['trial']:x for x in read(FOLDER/'rule-response.jsonl')
                  if x['checks'][0][1-x['side']]}
        self.assertEqual(len(source),7)
        self.assertEqual(len({r['control'] for r in rows}),24)
        self.assertEqual({r['trial'] for r in rows},set(source))
        for r in rows:
            item = source[r['trial']]
            self.assertEqual(r['delivery'],item['source'])
            self.assertEqual(rr.rp.sim.observation(r),r['expect'])
            self.assertEqual((r['compile_exit'],r['run_exit']),(0,0))
            name,a,b = r['control'].rsplit('-',2)
            self.assertEqual(name,r['trial'])
            self.assertEqual(item['checks'][int(a)][int(b)],r['status']=='pass')

    def test_review_isolation(self):
        report, = read(FOLDER/'containment-review.jsonl')
        previous, = read(FOLDER/'containment.jsonl')
        self.assertEqual(report['links'],525)
        self.assertEqual(report['partition'],previous['partition'])

    def test_meter_denominators(self):
        path = FOLDER/'industry-update.jsonl'
        self.assertEqual(digest(path),'0e98a854d682f59a0ed6051140509147d84c906db508f0c626265bff038f53fb')
        row, = read(path)
        self.assertEqual(row['original'],digest(FOLDER/'industry.jsonl'))
        base, = read(FOLDER/'industry.jsonl')
        jobs = 0
        for bank,pin in row['extra'].items():
            path = FOLDER/(bank+'.jsonl')
            self.assertEqual(digest(path),pin)
            jobs += len(list(read(path)))
        for tool in ('VCS','simv'):
            self.assertEqual(row['total'][tool]['jobs'],base['total'][tool]['jobs']+jobs)
        self.assertEqual(row['trial_bound'],len(set(base['sample']['trials'])|set(row['response_trials'])))
        self.assertEqual(row['all_simulated_files'],210)
