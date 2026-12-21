from importlib.util import find_spec
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from research.phase_t1.recompute import compare,tally


class Evidence(unittest.TestCase):
    def test_invalid_kept(self):
        items=[dict(executable='1',reward='0',total='128',errors='1',original='1',eliminated='1',new_errors='1'),
               dict(executable='0',reward='',total='128',errors='',original='',eliminated='',new_errors='')]
        for item in items:
            item.update(length='3',delivered='1',syntax=item['executable'],compiled=item['executable'],
                        cap='0',timeout='0',output_seen='0',prompt_seen='0',contract_seen='0',
                        boundary='',boundary_errors='')
        g=tally(items)
        self.assertEqual((g['correct'],g['n'],g['valid'],g['valid_rows'],g['regressed']),(0,2,1,128,1))
        items[1]['reward']='0'
        with self.assertRaises(AssertionError):
            tally(items)

    def test_cluster_and_order(self):
        g=[dict(i=str(i),level='G1',obj=str(i//2),contract=str(i),form='repair',reward=r)
           for i,r in enumerate(['1','1','0',''])]
        other=[dict(x,reward=r)for x,r in zip(g,['1','0','1','1'])]
        result=compare({'a':g,'b':other},['a'],['b'])
        self.assertEqual((result['clusters'],result['improved'],result['regressed']),(2,2,1))
        with self.assertRaises(AssertionError):
            compare({'a':g,'b':other[::-1]},['a'],['b'])


@unittest.skipUnless(find_spec('psutil') and find_spec('fcntl'),'Unix queue dependencies required')
class Limits(unittest.TestCase):
    def test_denied_before_launch(self):
        from research.phase_t1.queue import launch
        base=dict(kernel_pressure=1,available=6*1024**3,swap=0,disk_free=20*1024**3,response_seconds=.01)
        for change in [dict(kernel_pressure=4),dict(available=1024**3),dict(swap=1024**3),
                       dict(disk_free=7*1024**3),dict(response_seconds=.51)]:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                plan=root/'plan.json'
                plan.write_text(json.dumps(dict(jobs=[dict(name='mock',module='fit')],pins={})))
                with patch('research.phase_t1.queue.snapshot',side_effect=[base,dict(base,**change)]), \
                     patch('research.phase_t1.queue.os.nice'),patch('builtins.print'), \
                     patch('research.phase_t1.queue.subprocess.run') as call:
                    with self.assertRaises(SystemExit) as error:
                        launch(SimpleNamespace(storage=root,plan=plan))
                    self.assertEqual(error.exception.code,2)
                    call.assert_not_called()
                    self.assertEqual(json.loads((root/'journal.jsonl').read_text())['status'],'preflight_stop')


if __name__=='__main__':
    unittest.main()
