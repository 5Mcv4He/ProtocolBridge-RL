"""End-to-end offline checks without MLX, network access or simulators."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from collections import Counter

from research.phase_vii.archive import ROOT, load, digest
from research.phase_vii.diagnosis import preference_counts
from research.phase_vii.effects import score, joint
from research.phase_vii.evidence import cases
from research.phase_vii.multiscan import material
from research.phase_vii.rebuild import rebuild
from research.phase_vii.shortcut import choose
from research.phase_vii.uptake import uptake
from research.phase_vii.windows import windows, MODES
from task_families.scan_shadow.design import targets


class Release(unittest.TestCase):
    def test_partition(self):
        wave = list(load('wave'))
        extra = list(load('transfer'))
        self.assertEqual(Counter(x['split'] for x in wave),dict(fit=212,development=41,external=29))
        self.assertEqual({x['group'] for x in wave if x['split']=='external'} &
                         {x['group'] for x in wave if x['split']!='external'},set())
        self.assertEqual(len({h for x in wave for h in x['parents']}|{x['task'] for x in extra}),596)
        self.assertEqual(len({tuple(sorted(x['pair'])) for x in wave+extra}),314)

    def test_window_switch(self):
        for row in load('transfer'):
            for mode in MODES:
                group = list(windows(row,mode))
                self.assertEqual(len({x['text'] for x in group}),4)
                for j in (0,2):
                    a,b = group[j:j+2]
                    self.assertEqual(a['text'].split('Only window')[0],b['text'].split('Only window')[0])
                    self.assertNotEqual(a['truth'],b['truth'])
                self.assertEqual(score(group,[0,1,1,0])['robust'],0)
        for c in targets():
            self.assertEqual({n for n,s in material(c)[3]},set(range(32)))

    def test_position_trap(self):
        row = next(load('wave'))
        pred = {}
        for mode in ['direct','reverse']:
            a = list(cases(row,mode))
            pred['dev-'+mode] = [choose(r['text'])[0] for r in a]
            self.assertEqual([choose(r['text'])[1] for r in a],[0,1,0,1])
        self.assertEqual(joint(pred,'dev'),0)

    def test_first_edit(self):
        stats=uptake()
        self.assertEqual((stats['echo_head']['first_exact'],stats['echo_tail']['first_exact']),(6,19))

    def test_veto(self):
        p=preference_counts()
        self.assertEqual(p['proposed']-p['veto']-p['new_veto_after_serial'],3869)
        self.assertEqual(p['positive_rejections'],0)

    def test_pins(self):
        pins=json.loads((ROOT/'pins.json').read_text())
        self.assertEqual({p.name:digest(p) for p in ROOT.glob('*.ndjson.gz')},pins)

    def test_fit_manifest(self):
        with TemporaryDirectory() as d:
            for row in load('learning'):
                config = rebuild(row['run'],Path(d)/row['run'])
                self.assertEqual(config,row['config'])

    def test_collapsed_flag_inputs_are_rejected(self):
        from research.phase_vii.windows import route
        corpus=route(list(load('wave')),list(load('transfer')))
        a={q['text'] for q in corpus['train']['flags']}
        b={q['text'] for q in corpus['test']['window-flags']}
        self.assertEqual(len(a),4)
        self.assertEqual(a,b)
        self.assertEqual(next(load('interrupted'))['steps'],0)

    def test_asymmetric_presentations(self):
        from research.phase_vii.layout import layout
        data=layout(list(load('wave')),list(load('transfer')))
        for k,items in data['test'].items():
            self.assertEqual(len(items),128)
            for x in items:
                # Parse both windows separately without consulting the generator's truth table.
                slot=x['text'].split('Only window ')[1][0]
                programs=x['text'].split(' | ')
                def different(program):
                    part=program.split(slot+'=')[1]
                    return part[:3]!=part[7:10]
                self.assertEqual([i for i,p in enumerate(programs) if different(p)],[x['truth']])
