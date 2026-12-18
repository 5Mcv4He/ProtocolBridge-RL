from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from research.phase_iii import reader, delivery


class ProductTest(TestCase):
    def test_reader(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/'study'
            pin = delivery.export(root)
            records = list(reader.load(root,pin))
            counts = reader.summary([r for r,d in records])
            self.assertEqual([counts[k] for k in ('records','conditions','candidate','repair')],
                             [406,116,139,53])
            with self.assertRaises(ValueError):
                list(reader.load(root,'0'*64))
            path = root/'study.jsonl'
            path.write_bytes(path.read_bytes()+b' ')
            with self.assertRaises(ValueError):
                list(reader.load(root,pin))
            doc = records[0][1]
            doc['initial']['spec.md'] += '\n'
            with self.assertRaises(ValueError):
                reader.check(doc,set())

    def test_667_release(self):
        # Freeze the explicitly named cohorts even as later studies arrive.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/'public'
            pin = delivery.export(root,('partial-study','wave-study','active-study'))
            self.assertEqual(pin,'c11a980b92841102761220e41932a6b38713dddb9624751dea167494e6f777db')
            rows = list(reader.load(root,pin))
            self.assertEqual(sum(r['repair'] for r,d in rows),68)
            d = rows[0][1]
            proposal = next(t for c in d['calls'] for t in
                c['response']['choices'][0]['message'].get('tool_calls',[]) if t['function']['name']=='edit')
            proposal['function']['arguments'] = '{}'
            with self.assertRaisesRegex(ValueError,'arguments'):
                reader.check(d,set())
