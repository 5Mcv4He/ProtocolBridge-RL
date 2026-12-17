"""Missing process status can never certify a completed router suite."""
import unittest

from research.cross_model_interrupt import router_prefix


class RouterPrefix(unittest.TestCase):
    def setUp(self):
        self.cases = [dict(name=k) for k in ('first','next')]
        self.run = dict(name='first',category='pass',simulation_exit=0,reward=1)
        self.result = dict(public=True, reward=None, verification_complete=False,
                           verdict_determinate=False, category='infrastructure_error',
                           reason="TimeoutExpired: Command '['ssh', interrupted",compile_exit=0,
                           required_cases=['first','next'],cases=[self.run])

    def test_prefix(self):
        self.assertEqual(router_prefix(self.result,self.cases),self.cases[1])

    def test_invalid(self):
        for change in (dict(public=False),dict(reward=0),dict(reward=1),dict(verification_complete=True),
                       dict(verdict_determinate=True),dict(reason='General error'),dict(compile_exit=1),
                       dict(compile_reused=True),dict(cases=[]),dict(required_cases=['next','first']),
                       dict(cases=[self.run,dict(self.run,name='next')])):
            with self.assertRaises(ValueError):
                router_prefix(dict(self.result,**change),self.cases)

    def test_wrong_run(self):
        for change in (dict(reward=0),dict(simulation_exit=124),dict(name='next'),dict(category='invalid')):
            with self.assertRaises(ValueError):
                router_prefix(dict(self.result,cases=[dict(self.run,**change)]),self.cases)
