import unittest
from unittest.mock import patch

from research.phase_viii import mining as m


class HistoricalMining(unittest.TestCase):
    def test_lexical_limits(self):
        code = """
        // assign fake = a ? b : c;
        /* else if (busy) assign also_fake = a ? b : c; */
        initial $display("assign debug = a ? b : c;");
        assign out = start ? wide : format_q;
        assign nested = start ? flush ? a : b : z;
        assign ambiguous = a ? b : c;
        assign ambiguous = d;
        assign sliced = a ? source[7:0] : d;
        always @(posedge clk) if (busy) r <= out;
        """
        found, clock, priority = m.extract(code)
        self.assertEqual(found, {'out': m.Branch('start', 'wide', 'format_q')})
        self.assertTrue(clock)
        self.assertFalse(priority)

    def test_exact_exchange(self):
        a = 'wire out;assign out = start ? wide : format_q;'
        b = 'wire out;assign out = start ? format_q : wide;'
        old = m.extract(a)[0]['out']
        self.assertEqual(m.change(old, m.extract(b)[0]['out']), 'exchanged')
        self.assertEqual(m.change(old, m.Branch('!start', 'format_q', 'wide')), 'selector_and_data')
        self.assertTrue(m.isolated(a, b, 'out'))
        self.assertFalse(m.isolated(a, b + 'wire enable;', 'out'))

    def test_scalar_counterfactuals(self):
        labels = m.controls('out', m.Branch('start', 'wide', 'format_q'))
        self.assertEqual(labels['correct']['mismatch'], [])
        self.assertEqual(labels['exchanged']['mismatch'], ['001', '010', '101', '110'])
        self.assertEqual(labels['high_only']['mismatch'], ['001', '010'])
        self.assertEqual(labels['low_only']['mismatch'], ['101', '110'])
        with self.assertRaises(ValueError):
            m.controls('out', m.Branch('start', 'wide', 'wide'))

    def test_archive_mismatch(self):
        doc = dict(slot=dict(trial='probe', initial='mismatch'),
                   task=dict(deliverable='m.sv'), initial={'m.sv': 'wire x;'}, trace=[])
        with patch.object(m, '_archives', return_value=[('test', doc)]):
            with self.assertRaisesRegex(ValueError, 'Version changed'):
                list(m.snapshots())

    def test_no_cross_question_pair(self):
        a = dict(comparable=True, question='q', answer='a', module='one', passed=True, run='r',
                 id='case', mode='edit', parent='p', spec='x', initial='file', mask=0, prompt='p')
        b = dict(a, answer='b', module='two', passed=False)
        self.assertEqual(list(m.pairs([a, dict(b, question='other')])), [])
        self.assertEqual(list(m.pairs([a, dict(b, comparable=False)])), [])
        self.assertEqual(len(list(m.pairs([a, a, b, b]))), 1)
        with self.assertRaisesRegex(ValueError, 'Conflicting grades'):
            list(m.pairs([a, dict(a, passed=False)]))

    def test_published_evidence(self):
        doc = m.read(m.OUT)
        self.assertEqual(doc['handoff'], m.contrasts())
        self.assertEqual(doc['handoff']['contrasts'], 141)
        self.assertEqual(sum(v['n'] for v in doc['handoff']['studies'].values()), 3808)
        raw = doc['public_rtl']
        self.assertEqual(raw['unique']['files'], 44216)
        self.assertEqual(sum(raw['finite_witnesses'].values()), 729)
        self.assertEqual(sum(v['n'] for v in raw['peer_proxy'].values()), 9848)
        self.assertEqual(raw['isolated']['exchanged'], 1)
        for kind, count in raw['isolated'].items():
            self.assertEqual(sum(raw['isolated_public'][kind].values()), count)
