"""Replay the published study and challenge provenance and delivery edges."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.semantic_calibration_v1 import ROOT, build, check_call, read
from research.semantic_closure_v1 import close, reconcile, WAVES


class Closure(unittest.TestCase):
    def test_rebuild(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)/'replay'
            build(dest, WAVES)
            for path in dest.iterdir():
                self.assertEqual(path.read_bytes(), (ROOT/'results'/path.name).read_bytes())
        self.assertEqual(close(), read(ROOT/'results/closure.json'))

    def test_grade_receipts(self):
        rows = read(ROOT/'probes-audit.json')['evidence']
        events = read(ROOT/'probe-review.json')['events']
        for patch in [dict(checked=0),dict(compile_exit=1),dict(simulation_exit=1),
                      dict(source_sha256='0'*64),dict(distinct_signatures=0),dict(verification_complete=False)]:
            with self.assertRaises(ValueError):
                reconcile(events,[dict(rows[0], **patch),*rows[1:]])
        for changed in [rows[:-1], rows+[rows[0]]]:
            with self.assertRaises(ValueError):
                reconcile(events,changed)

    def test_refused_edit_is_not_a_write(self):
        folder = ROOT/'delivery/exchange/sc1-f-00'
        record = read(folder/'training/rollouts.jsonl')
        action = read(ROOT/'delivery/summary.json')['rows'][0]['actions'][4]
        call, event = record['native_calls'][4],record['tool_events'][4]
        request = folder/call['arguments_artifact']['file']
        self.assertEqual([k for k,v in json.loads(request.read_bytes(),object_pairs_hook=list)].count('file'),2)
        self.assertEqual(call['tool'],'edit')
        check_call(call,action,event)
        with self.assertRaises(ValueError):
            check_call(dict(call,executed=True),dict(action,executed=True),dict(event,executed=True))
        with self.assertRaises(ValueError):
            check_call(call,action,dict(event,observation={'status':'EDITED'}))
        with self.assertRaises(ValueError):
            check_call(dict(call,model_receipt_confirmed=False),action,event)
