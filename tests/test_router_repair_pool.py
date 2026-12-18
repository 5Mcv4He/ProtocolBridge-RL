from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from research.phase_iii import repair_pool as rp, write_gap as wg


class GuardedRepairs(TestCase):
    def test_no_old_contract(self):
        values = rp.released()
        self.assertEqual(len(values),5)
        with TemporaryDirectory() as d:
            for k,s in values.items():
                dest = Path(d)/k
                with self.assertRaises(ValueError):
                    rp.materialize(dict(s,spec='old'),dest)
                meta,files = rp.materialize(s,dest)
                self.assertEqual(set(files),{'spec.md','bridge.sv'})
                self.assertEqual(meta['task_id'],k)
                self.assertTrue(files['spec.md'].read_text().endswith(rp.gate.router.NOTE))

    def test_primary_is_insufficient(self):
        role = 'public-03'
        data = rp.v.read(rp.ROOT/'router-repair/guarded-repair-1.json')
        slot = data['slot']
        records = rp.v.read(rp.ROOT/'router-receipts.json')[slot['trial']]
        check = records['roles'][role]
        receipt = data['public'][role]
        self.assertEqual(check['primary'],1)
        self.assertEqual(receipt['reward'],0)
        rp.review.verify(data,slot,records)
        for variant in ('missing','role','source','compile','observation'):
            bad = deepcopy(check)
            if variant=='missing':
                bad['checks'].pop('cancel_w')
            elif variant=='role':
                bad['input_digest'] = records['roles']['terminal']['input_digest']
            else:
                proof = bad['checks']['cancel_aw']
                if variant=='compile':
                    proof['compile_exit'] = 1
                elif variant=='source':
                    proof['source'] = 'unknown'
                else:
                    proof.update(status='pass',observations=0)
            with self.assertRaises(ValueError):
                rp.review.check(slot,'public',receipt,bad)

    def test_channel_specific_stall(self):
        rows = wg.bank.records('write-gap.jsonl')
        self.assertEqual(len(rows),58)
        for z in rows:
            meta = {k:z[k] for k in ('first','variant','trial')}
            outcome = wg.check(meta,z)
            if z['variant']=='submission' and z['trial']=='guarded-repair-4':
                self.assertEqual(outcome,'blocked_w' if z['first']=='aw' else 'blocked_aw')
                with self.assertRaises(ValueError):
                    wg.check(meta,dict(z,check='early'))
