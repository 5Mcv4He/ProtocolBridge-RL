from dataclasses import replace
from unittest import TestCase

from research.phase_iii import challenges as bank


class PinChallenges(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probes = list(bank.ahb())

    def test_bind_pair(self):
        for pattern,count in [('completion_data',48),('completion_error',120)]:
            rows = list(bank.select(self.probes,obligation=pattern))
            self.assertEqual(len({r.task for r in rows}),24)
            self.assertEqual(sum(r.obligation==pattern for r in rows),count)
            self.assertTrue(all('hole' not in r.schedule for r in rows))
        holes = list(bank.select(self.probes,obligation='default_response'))
        self.assertEqual(len(holes),4)
        self.assertTrue(all(r.drive[2]==1 for r in holes))

    def test_incomplete_schedule(self):
        task = self.probes[0].task
        cases = list(bank.select(self.probes,task,'completion_data'))
        self.assertEqual(len(cases),6)
        with self.assertRaises(ValueError):
            list(bank.select(cases[1:]))
        with self.assertRaises(ValueError):
            list(bank.select([replace(cases[0],drive=cases[-1].drive),*cases[1:]]))
        with self.assertRaises(ValueError):
            list(bank.select(cases,obligation='default_response'))

    def test_packages(self):
        routes = list(bank.rebuild.recipes())
        self.assertEqual(sorted(k for k,_,_ in routes),[1,1,2,2,2])
        self.assertEqual(sum(len(p['history']) for _,_,p in routes),4)
