"""Synthetic rows check missing sessions, not model performance."""
import unittest
from research.cross_model_repeatability import compare, SERVICES


class Repeatability(unittest.TestCase):
    def setUp(self):
        self.matrix = [dict(task='bridge', family='ahb', base='base', condition='same',
                            trial=f'{n}-{model}', repeat=n, provider=model)
                       for n in (1,2) for model in (SERVICES if n==1 else SERVICES[::-1])]

    def check_rows(self, values):
        rows = {slot['trial']:dict(slot, reward=reward, reviewed=reward!='interruption',
                                    submitted=reward in (1,0),source='same' if reward in (1,0) else None)
                for slot, reward in zip(self.matrix,values)}
        for r in rows.values():
            if not r['reviewed']:
                r['reward']=None
        return compare(self.matrix,rows,1,2)

    def test_reversed_schedule_does_not_reverse_winner(self):
        data=self.check_rows([1,0,0,1])
        self.assertEqual(data['counts']['same_direction'],1)
        self.assertEqual(data['by_model']['deepseek']['same_file'],1)
        self.assertEqual(data['conditions'][0]['trials']['qwen'],['1-qwen','2-qwen'])
        self.assertEqual(data['by_base']['base']['four_binary'],1)

    def test_change_and_same_bytes_alarm(self):
        data=self.check_rows([1,0,1,0])
        self.assertEqual(data['counts']['opposite_direction'],1)
        self.assertEqual(data['by_model']['deepseek']['same_file_conflicting_rewards'],1)
        self.assertEqual(self.check_rows([1,0,1,1])['counts']['became_tie'],1)
        self.assertEqual(self.check_rows([1,1,0,0])['counts']['initial_difference'],0)

    def test_unfinished_is_not_a_loss(self):
        for value in (None,'interruption'):
            result=self.check_rows([1,0,value])
            self.assertEqual(result['counts']['both_started_later'],0)
            self.assertEqual(result['changes']['deepseek/pending'],1)
            result=self.check_rows([1,0,value,1])
            self.assertEqual(result['counts']['both_started_later'],1)
            self.assertEqual(result['counts']['four_binary'],0)
            self.assertEqual(result['changes']['deepseek/unresolved'],1)
            self.assertIsNone(result['conditions'][0]['same_submitted_bytes']['qwen'])
            self.assertEqual(result['by_model']['qwen']['fail/'+('interrupted' if value else 'null')],1)

    def test_invalid_pair(self):
        for field in ('trial','base','family','condition','task','repeat'):
            matrix=[dict(s) for s in self.matrix]
            matrix[-1][field]=matrix[0][field] if field in ('trial','repeat') else 'drift'
            with self.assertRaises(ValueError):
                compare(matrix,{},1,2)
