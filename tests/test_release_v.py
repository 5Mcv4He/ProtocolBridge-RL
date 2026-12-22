from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest
from collections import Counter

from research.phase_iv6.coverage import digest,read
from research.phase_v import catalog,release,consume,unfilled


class ProductTests(unittest.TestCase):
    def test_catalog_and_counts(self):
        full = catalog.extended_inventory()
        self.assertEqual(len(full),1125)
        self.assertEqual(full[:1091],catalog.inventory())
        self.assertEqual(list(catalog.select(extended=True)),list(catalog.select()))
        self.assertEqual(full,list(read(release.DATA/'extended.jsonl')))
        summary = release.summary()
        report = release.audit(release.DATA/'results')
        self.assertEqual(report['overall']['success'],summary['current']['success'])
        self.assertEqual(report['reviewed_extended'],{'2':20,'3':983,'5':27,'8':95})
        self.assertEqual(report['confirmed'],107)
        self.assertEqual(len(summary['conflicts']),18)
        self.assertEqual(report['moves']['cleared']['no_matching_observation'],32)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'original'
            path.write_bytes((release.DATA/'current3277.jsonl').read_bytes()+b' ')
            with self.assertRaises(ValueError):
                consume.authenticated(path,release.CURRENT)

    def test_resource_stop(self):
        pending = list(unfilled.remaining())
        self.assertEqual(pending,list(read(release.DATA/'not-launched.jsonl')))
        self.assertEqual(len({r['config'] for r in pending}),20)
        index = release.DATA/'development/recovery-14.jsonl'
        counts = Counter()
        for b in read(index):
            for row in read(index.parent/b['batch']/'records.jsonl'):
                counts[row['slot']['condition']] += 1
        self.assertEqual(Counter(counts.values()),{2:20,3:36})

    @unittest.skipUnless(os.getenv('PB_IV'),'Set PB_IV for independent replay')
    def test_controller_entry(self):
        for name in ('compact','sensor'):
            row = next(catalog.select('comprehensive',bank=name,extended=True))
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                prefix = Path(os.environ['PB_IV'])
                catalog.operate(row,root/'start',prefix=prefix)
                file = root/'start'/row['file']
                v = catalog.operate(row,root/'check',file,prefix)
                self.assertEqual((v['source'],v['reward']),(digest(file),0))
                with self.assertRaises(ValueError):
                    catalog.operate(dict(row,initial='different'),root/'other',file,prefix)
