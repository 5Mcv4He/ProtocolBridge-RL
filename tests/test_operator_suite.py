from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.phase_iii import suite


class SuiteTest(TestCase):
    def test_unchanged_bytes_across_objectives(self):
        profiles = ('cells','pairs','encoding','logic-study','witnesses','pin-study',
                    'active-study','partial-study','service0','service1','scope-study',
                    'wave-study','reduce-study')
        options = list(suite.choices(profiles))
        self.assertEqual(sum(s['sessions'] for s in options),807)
        self.assertEqual(len(options),526)
        self.assertEqual(len({r['base_condition'] for r in options}),232)
        self.assertEqual(sum(bool(r['aliases']) for r in options),20)
        self.assertEqual({r['profile'] for r in options if r['aliases']},{'wave-study'})

    def test_visible_workspace(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _,meta,files,_,_ = suite.bind('logic-study','logic-0-00-1',root/'trusted')
            suite.export(files,root/'visible')
            self.assertEqual({f.name for f in (root/'visible').iterdir()},
                             {'spec.md',meta['deliverable']})
            with self.assertRaises(FileExistsError):
                suite.export(files,root/'visible')
            with self.assertRaises(ValueError):
                suite.inventory('generated')
