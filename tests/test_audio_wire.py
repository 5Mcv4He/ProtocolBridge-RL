from unittest import TestCase
from research.phase_iv import audio_wire as w


class Wire(TestCase):
    def test_archive(self):
        d = w.json.loads((w.ROOT/'audio.json').read_text())
        self.assertEqual(w.review(d)['frames'],40)
        d['left']['offsets'][1] = 0
        with self.assertRaises(ValueError):
            w.review(d)

    def test_alignment(self):
        seq = [(11+n,217-3*n) for n in range(5)]
        vec = ''.join(f'{a:08b}{b:08b}' for a,b in seq)
        ws = 'zz'+('1'*8+'0'*8)*5+'1'
        a,b = 'zz'+vec+'0','zzz'+vec
        rows = [''.join(s) for s in zip(ws,a,b,'1'*83,ws,b,a,strict=True)]
        self.assertEqual(w.decode(rows,8,(0,1)),[seq,seq])
        with self.assertRaises(ValueError):
            w.decode(rows,8,(0,0))
        damaged = rows.copy()
        damaged[25] = '0'*7
        with self.assertRaises(ValueError):
            w.decode(damaged,8,(0,1))
