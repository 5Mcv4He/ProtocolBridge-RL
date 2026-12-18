import json
import unittest
from collections import Counter
from research.phase_ii import activation, coverage, hold, hold_analysis, mux
from research.phase_ii.audit import fingerprint


class ReviewTracks(unittest.TestCase):
    def test_reconciliation(self):
        rows=coverage.records()
        self.assertEqual(len({r['trial'] for r in rows}),835)
        self.assertEqual(Counter(r['reward'] for r in rows),{1:536,0:282,None:17})
        invalid=[r for r in rows if r['method']=='site' and r['reward'] is None]
        self.assertEqual(Counter(r['evidence'] for r in invalid),{'pass':1,'direction':1})

    def test_wrong_scope(self):
        c,k,src,_=next(mux.entries())
        mat=mux.material(c)
        first=coverage.read('mux')[0]
        for change in [dict(source=''),dict(vectors=''),dict(observations=0)]:
            with self.assertRaises(ValueError):
                coverage.observe(dict(first,**change),c['task_id'],k,mat,src)
        for bad in [[0,4,0,0,0,1,0,0,1],[1,2,0,15,0,1,0,0,1]]:
            with self.assertRaises(ValueError):
                activation.single([bad])

    def test_controls(self):
        items=list(hold.inventory())
        target=hold.boundary(items[0][1]['spec.md'])
        sources={k:items[i][0]['initial'] for k,i in [('start0',0),('start1',2)]}
        for k,delta in [('early',1),('late',-1),('legal',0)]:
            value=dict(target,y=[target['y'][0]+delta,target['y'][1]])
            sources[k]=fingerprint(json.dumps(value,sort_keys=True))
        checks=coverage.read('hold-controls')
        self.assertEqual(len(checks),10)
        self.assertEqual({(r['case'],r['evaluation_role']) for r in checks},
                         {(k,j) for k in sources for j in ['public','terminal']})
        for r in checks:
            self.assertEqual(r['source_sha256'],sources[r['case']])
            self.assertEqual(r['checks'],8)
            self.assertEqual(r['reward'],int(r['case']=='legal'))
        summary=hold_analysis.report()['summary']
        self.assertEqual((summary['submitted'],summary['binary'],summary['successes']),(8,4,0))
