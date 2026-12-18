from copy import deepcopy
from unittest import TestCase
from research.phase_iii import reader, delivery


class Product(TestCase):
    def test_sparse_metadata(self):
        rows = [({'trial':'x'},{}),({'trial':'y','paired_start':'from'}, {})]
        self.assertEqual(reader.select(rows,['paired_start=from']),rows[1:])
        self.assertEqual(reader.select(rows,['paired_start=null']),[])
        with self.assertRaises(ValueError):
            reader.select(rows,['trial=missing','typo=condition'])

    def test_pre_dispatch(self):
        doc = delivery.v.read(delivery.ROOT/'generated/generated-0-5.json')
        z = reader.signals(doc)
        self.assertEqual((z['disposition'],z['public_checks'],z['attempted']),
                         ('interrupted',5,6))
        altered = deepcopy(doc)
        next(iter(altered['public'].values()))['evaluation_role'] = 'terminal'
        with self.assertRaises(ValueError):
            reader.signals(altered)

    def test_costs(self):
        rows = []
        for z in delivery.rows('generated'):
            doc = delivery.v.read(delivery.ROOT/'generated'/(z['trial']+'.json'))
            row = delivery.entry('generated',z,doc)
            row.update(reader.signals(doc))
            rows.append(row)
        report = reader.panels(rows)['all']
        self.assertEqual(report['public_checks'],51)
        self.assertEqual(report['tokens_per_solution'],round(1733755/3))
        self.assertEqual(report['dispositions'],dict(success=3,failure=10,unsubmitted=4,interrupted=1))
        self.assertIsNone(reader.panels([])['all']['tokens_per_repair'])
