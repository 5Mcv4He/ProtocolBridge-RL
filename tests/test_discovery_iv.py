"""Open regeneration of discovery starts under the new integration obligation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import os
from research.phase_iii import observe
from research.phase_iv import suite,page_revision as rev


class Integration(TestCase):
    def test_binding(self):
        slots = list(suite.index('page-revised').values())
        self.assertEqual(len(slots),112)
        self.assertEqual(len({r['condition'] for r in slots}),56)
        old = list(suite.index('page-budget').values())
        pairs = {(z['condition'],z['arm']):z for z in old}
        for s in slots:
            r = pairs.pop((s['parent_condition'],s['arm']))
            self.assertEqual((s['initial'],s['limits']),(r['initial'],r['limits']))
            for key in ('condition','spec','verifier'):
                self.assertNotEqual(s[key],r[key])
        self.assertFalse(pairs)
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            rev.materialize(dict(slots[0],verifier=old[0]['verifier']),Path(tmp))

    @skipUnless(os.environ.get('PB_IV'),'Needs Icarus')
    def test_interactions(self):
        v = suite.v
        iv = Path(os.environ['PB_IV'])
        for slot in suite.index('page-revised').values():
            with self.subTest(slot=slot['trial']),TemporaryDirectory() as tmp:
                base = Path(tmp)
                meta,files,g,review = suite.materialize('page-revised',slot['trial'],base/'input',iv)
                session = v.start(base,meta,files,g.grade,v.Limits(**slot['limits']))
                observe.attach(session,slot)
                for name in files:
                    self.assertEqual(session.handle(dict(tool='read',file=name))['file'],name)
                if slot['origin']!='design':
                    self.assertEqual(session.handle(dict(tool='test'))['status'],'FAIL')
                code = g.c.program('linear' if slot['arm']=='T2' else 'parallel')
                self.assertEqual(session.handle(dict(tool='edit',content=code))['status'],'EDITED')
                self.assertEqual(session.handle(dict(tool='test'))['status'],'PASS')
                self.assertEqual(session.handle(dict(tool='submit'))['status'],'SUBMITTED')
                self.assertEqual(session.finalize(True)['reward'],1)
                src = session.out/'submission'/session.filename
                self.assertEqual(g.grade(src,base/'reserved','heldout')['reward'],1)
