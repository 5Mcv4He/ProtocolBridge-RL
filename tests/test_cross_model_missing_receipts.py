"""Replay the exported interruptions without calling either provider."""
from copy import deepcopy
import unittest

from research import cross_model_checkpoint as cp
from research import cross_model_banked_reset as bank
from research.cross_model_v1.episode import read, sha


class MissingReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries, cls.matrix = cp.campaign.inventory(cp.HOME/'registry')

    def test_interruption_replay(self):
        for position, category in [(457, 'infrastructure_error'),
                                   (469, 'provider_read_timeout'),
                                   (501, 'test_timeout')]:
            with self.subTest(position=position):
                slot = self.matrix[position-1]
                entry = self.entries[slot['condition']]
                row = read(bank.ROOT/'interruptions'/(slot['trial']+'.json'))
                result = cp.interrupted(row, slot, entry)
                self.assertEqual(result['category'], category)
                self.assertIsNone(result['reward'])
                self.assertFalse(result['reviewed'])
                self.assertFalse(result['submitted'])
                self.assertFalse(row['trace'][-1]['observation_delivered'])
                changed = deepcopy(row)
                changed['trace'][-1]['observation_delivered'] = True
                with self.assertRaises(ValueError):
                    cp.interrupted(changed, slot, entry)
                if position == 469:
                    self.assertEqual(len(row['requests']), 7)
                    self.assertIsNone(row['unanswered']['usage'])
                    for change in (dict(request='0'*64), dict(index=7), dict(reserve={})):
                        bad = dict(row, unanswered=dict(row['unanswered'], **change))
                        with self.assertRaises(ValueError):
                            cp.interrupted(bad, slot, entry)

    def test_same_symptom_distinct_sources(self):
        sources = set()
        for trial, name in [(bank.KEY, 'banked-reset'), (bank.REPEAT, 'banked-reset-repeat')]:
            path = bank.ROOT/'interruptions'/(trial+'.json')
            observation = read(bank.ROOT/(name+'.json'))
            self.assertEqual(observation['interruption'], sha(path))
            receipt = read(path)
            bank.original(receipt, trial)
            measured = observation['observations']['observed']
            self.assertEqual(measured['source'], receipt['candidate'])
            sources.add(measured['source'])
            self.assertEqual(measured['waits'], {str(i): 'commit=1 retired=1 reads=1' for i in (1,4,7)})
        self.assertEqual(len(sources), 2)
