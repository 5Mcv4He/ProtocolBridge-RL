import unittest

from research.phase_vii.generalization import align, reorder, two_fields


class Alignment(unittest.TestCase):
    def test_same_contract_across_layouts(self):
        for panel in (reorder, two_fields):
            rows = panel.data()['test']
            lookup = {row['prompt']: row for row in rows}
            for row in rows:
                result = align.normalize(row['prompt'])
                self.assertEqual(result, align.normalize(result))
                self.assertEqual(row['starter'], lookup[result]['starter'])
                version = 1 if panel == two_fields else 2
                self.assertEqual(row['id'].split('/')[version], lookup[result]['id'].split('/')[version])

    def test_reject_ambiguity_and_inconsistent_input(self):
        prompt = two_fields.data()['test'][0]['prompt']
        for bad in ('garbage', prompt.replace('duration is', 'amplitude is'),
                    prompt.replace('good_width:', 'in_band:'),
                    prompt.replace('window: 29', 'window: 70'), prompt + ' approve'):
            with self.assertRaises(ValueError):
                align.normalize(bad)

    def test_history_oracle(self):
        from research.phase_vii.generalization import history_events as history
        for obj in two_fields.SYSTEMS:
            for v in (0, 1):
                for stream in (history.events(), two_fields.stimulus(3846)):
                    seq = list(stream)
                    self.assertEqual(list(history.expected(obj, v, seq)), list(two_fields.oracle(obj, v, seq)))

    def test_duration_escape(self):
        from research.phase_vii.generalization import history_events as history
        # A broken detector accepts length 2 only. A ref event is the
        # out-of-band sample immediately following an accepted pulse.
        def misses(seq):
            before = 0
            missed = 0
            for (_, word), packed in zip(seq, history.expected('pulse', 0, seq), strict=True):
                if packed >> 6 > before >> 6 and (before & 63) != 2:
                    missed += 1
                before = packed
            return missed
        self.assertEqual(misses(list(history.initial_events())), 0)
        self.assertGreater(misses(list(history.events())), 0)

    def test_training_contrasts(self):
        from research.phase_vii.generalization import coupled
        arms = coupled.training()[0]
        self.assertEqual(arms, reorder.intervention(False, False))
        for order, endpoint in ((False, True), (True, False), (True, True)):
            contrast = reorder.intervention(order, endpoint)
            for name, rows in arms.items():
                self.assertEqual(len(rows), 64)
                for i, (left, right) in enumerate(zip(rows, contrast[name], strict=True)):
                    self.assertEqual(left['answer'], right['answer'])
                    self.assertEqual(left['prompt'].split('endmodule')[0], right['prompt'].split('endmodule')[0])
                    self.assertEqual(right['prompt'].count('Last included slot'),
                                     ((i >> 3) & 3).bit_count() if endpoint else 0)
                    def names(row):
                        return [s.split(':')[0] for s in row['prompt'].splitlines() if 'is an unsigned' in s]
                    self.assertEqual(names(left)[::-1] if order and i & 4 else names(left), names(right))

    def test_editor_does_not_have_the_answer(self):
        from research.phase_vii.generalization import field_debug as debug
        draft = two_fields.source('retry', 0, 3)
        self.assertEqual(draft, two_fields.source('retry', 1, 3))
        self.assertEqual(debug.limit_edits(draft, draft), draft)
        self.assertIsNone(debug.limit_edits(draft, draft + '\nassign eligible = 1;'))
        for v in (0, 1):
            rtl = two_fields.source('retry', v)
            broken = rtl.replace('\nend\nassign y', '\nassign y')
            self.assertNotEqual(rtl, broken)
            self.assertEqual(debug.close_block(broken), rtl)
            self.assertEqual(debug.limit_edits(draft, broken), rtl)

    def test_equivalent_layouts(self):
        from research.phase_vii.generalization import layout
        from research.phase_vii.generalization.terminators import imbalance
        rows = layout.data()['test']
        self.assertEqual(len({r['starter'] for r in rows}), 6)
        for item in rows:
            rtl = item['prompt'].split('endmodule')[0] + 'endmodule'
            form, obj, v, mode = item['id'].split('/')
            self.assertEqual(imbalance(rtl), 0)
            self.assertEqual(imbalance(rtl + '\n// begin'), 0)
            self.assertEqual(imbalance(rtl.replace('end ', '', 1)), 1)
            self.assertEqual(imbalance('assign y = d;'), None)
            self.assertEqual(imbalance(rtl + '\n' + rtl), None)
            self.assertEqual('always @(posedge clk) begin' in rtl, form == 'early')
            self.assertEqual(rtl.index('assign y =') < rtl.index('always'), form != 'flat')

    def test_size_comparison(self):
        from research.phase_vii.generalization import scale_report
        result = scale_report.report()
        self.assertEqual(set(result), {'05', '15', '3'})
        for cells in result.values():
            self.assertEqual(cells['all']['n'], 100)
            for item in cells.values():
                _, old, new = item['passes']
                self.assertEqual(old + item['matched']['won'] - item['matched']['lost'], new)

    def test_factorial_accounts_for_wins_and_losses(self):
        from research.phase_vii.generalization import factorial
        report = factorial.factorial()
        for entry in report['order'].values():
            self.assertEqual(entry['n'], 32)
            a, b, c, d = entry['cells']
            self.assertEqual((d - c) - (b - a), 32 * entry['interaction'])
            self.assertEqual([won - lost for won, lost in entry['changes']], [b - a, d - c])

    def test_layout_matching(self):
        from research.phase_vii.generalization import factorial
        results = factorial.placement()
        for cells in results.values():
            self.assertEqual(len(cells), 6)
            for counts in cells.values():
                self.assertEqual(counts['n'], 16)
                self.assertEqual(counts['before'] + counts['won'], counts['after'] + counts['lost'])
