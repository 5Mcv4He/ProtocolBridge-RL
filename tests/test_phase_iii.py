import json
from itertools import product
from pathlib import Path
import unittest

from research.phase_ii.probes import fifo
from research.phase_iii import feedback, fifo_study, settling


class Trials(unittest.TestCase):
    def test_first_error(self):
        alphabet = list(product(range(5),range(2),range(2)))
        for rows in product(alphabet, repeat=3):
            state = ((), False)
            first = None
            for i, row in enumerate(rows, 1):
                state = fifo(2, 'legal', state, row)
                if state[1]:
                    first = i
                    break
            signal = feedback.alarm(rows, 2)
            self.assertEqual(first, signal and signal[0])
        full = [[1,i,0] for i in range(5)]
        self.assertIsNone(feedback.alarm(full+[[3,7,0],[2,0,1]],5))
        self.assertEqual(feedback.alarm(full+[[3,7,1]],5), (6,5,'retired_id'))

    def test_matched_replay(self):
        s = fifo_study.summary(fifo_study.review())
        self.assertEqual((s['starts'], s['tokens'], s['tests']), (12,210339,41))
        self.assertEqual(s['outcomes'],
                         {'pass':2,'length':3,'overflow':1,'empty':1,'retired_id':5})
        self.assertEqual(s['repair_opportunity_chain'], 1)

    def test_tamper(self):
        path = fifo_study.ROOT/'fifo-1-3.json'
        for key, change in [('slot','feedback'),('terminal','source_sha256'),
                            ('initial','tests.json'),('stop','reason')]:
            d = json.loads(path.read_bytes())
            d[key][change] = 'category'
            with self.assertRaises(ValueError):
                fifo_study.verify(d)
        d = json.loads(path.read_bytes())
        d['trace'][2]['observation']['public_legality']['first_illegal_row_1_based'] += 1
        with self.assertRaises(ValueError):
            fifo_study.verify(d)


class Settling(unittest.TestCase):
    def test_limits(self):
        for r in (True, 0, 2001.2, '1000\n.end'):
            with self.assertRaises(ValueError):
                settling.Line(r)
        with self.assertRaises(ValueError):
            settling.Line(1440).compare(2.03, .499)
        with self.assertRaises(ValueError):
            settling.Line(1000).compare(1.698, float('nan'))

    def test_records(self):
        doc = json.loads(Path('experiments/phase-iii/lines.json').read_bytes())
        rows = list(settling.review(doc))
        self.assertEqual({z['outcome'] for z in rows}, {'late','settled','boundary'})
        self.assertLess(max(abs(z['error_ps']) for z in rows if z['refined']), .05)
        with self.assertRaises(ValueError):
            list(settling.review(doc[:-1]))

    def test_readback(self):
        s = ' t50=   1.7029n\n sample= 629.4023m\n ***** job concluded'
        self.assertAlmostEqual(settling.measurements(s)[0], 1.7029)
        for text in (s+s, s.replace('629.4023m','failed'), s[:-4]):
            with self.assertRaises(ValueError):
                settling.measurements(text)
