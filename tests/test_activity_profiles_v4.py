import unittest
from hashlib import sha256

from scripts.activity_profiles_v4 import HOME, fifo, trim, profile, read, sha


class ProfileBoundaries(unittest.TestCase):
    def test_source_and_role(self):
        for module,name in ((fifo,'M'),(trim,'T')):
            item = read(HOME/name/'results.json')['rows'][0]
            event = item['tests'][0]
            source = (HOME/name/'exchange'/item['trial_id']/'artifacts'/(event['sha256']+'.txt')).read_bytes()
            r = item['grade_audit'][0]
            self.assertEqual(sha256(source).hexdigest(),r['source_sha256'])
            def message(file,receipt):
                if name=='M':
                    return module.alarms(None,r['goal'],file,receipt)
                return module.observe(None,file,receipt)
            for role in ('heldout','terminal'):
                with self.assertRaises(ValueError):
                    message(source,dict(r,evaluation_role=role))
            with self.assertRaises(ValueError):
                message(source+b' ',r)

    def test_actual_failures(self):
        m = read(HOME/'M/alarms.json')
        t = read(HOME/'T/trim.json')
        self.assertEqual(m['observer'],sha(fifo.__file__))
        self.assertEqual(t['observer'],sha(trim.__file__))
        self.assertEqual(len(m['rows']),15)
        self.assertEqual(max(r['signatures'] for r in m['rows']),4)
        self.assertFalse(any(r['feedback_sent'] for r in m['rows']+t['rows']))
        rows = [x['details'] for x in t['rows'] if x['status']=='FAIL']
        self.assertEqual(len(rows),12)
        self.assertEqual(sum(x['distinct']==x['required'] for x in rows),8)
        self.assertFalse(any(x['minimum_met'] for x in rows))

    def test_lexical_boundary(self):
        self.assertEqual(profile.plan(),read(profile.PLAN))
        for key,role,raw,target in profile.examples():
            if target=='invalid':
                with self.assertRaises(ValueError):
                    profile.parse(raw)
            else:
                self.assertEqual(profile.parse(raw),raw)
                with self.assertRaises(ValueError):
                    profile.parse(raw+b' initial $finish;')

    def test_only_last_lf(self):
        from research import site_newline_v4 as ending
        for label,raw,entry in ending.inputs():
            key = entry['key']
            self.assertTrue(ending.accepts(key,raw))
            self.assertTrue(ending.accepts(key,raw+b'\n'))
            for different in [b' '+raw,raw+b'\n\n',raw+b' // comment',raw[:-1]]:
                self.assertFalse(ending.accepts(key,different))
