from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.cross_model_interrupt import confirm_timeout,sha


class WatchdogEvidenceTests(unittest.TestCase):
    def record(self, folder, text, exit_code=0):
        log=folder/'sim-reset-3-pipeline-0.log'
        log.write_text(text)
        verdict=dict(category='test_timeout',reward=None,verification_complete=False)
        run=dict(label=log.stem,execution=dict(exit_code=exit_code,log_sha256=sha(log)),verdict=verdict)
        return dict(**verdict,compile=dict(exit_code=0),runs=[dict(verdict={'reward':1}),run])

    def test_finite_timeout_requires_unique_hashed_marker(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            line='PB_A2P_TIMEOUT accepted=1 completed=1\n'
            record=self.record(folder,line)
            confirm_timeout(record,folder)
            self.record(folder,line+'\n')
            with self.assertRaises(ValueError):
                confirm_timeout(record,folder)
            for text in ('',line*2,'PB_A2P_DONE\n'+line,line+'PB_INFRA\n',line.replace('1','x')):
                with self.assertRaises(ValueError):
                    confirm_timeout(self.record(folder,text),folder)

    def test_never_promote_or_hide_failures(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            r=self.record(folder,'PB_A2P_TIMEOUT accepted=1 completed=1\n')
            for patch in (dict(reward=0),dict(reward=1),dict(verification_complete=True),
                          dict(compile={'exit_code':1}),dict(category='infrastructure_timeout')):
                with self.assertRaises(ValueError):
                    confirm_timeout(dict(r,**patch),folder)
            r['runs'][0]['verdict']['reward']=0
            with self.assertRaises(ValueError):
                confirm_timeout(r,folder)

    def test_external_timeout_stays_separate(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            r=self.record(folder,'no verdict',124)
            with self.assertRaises(ValueError):
                confirm_timeout(r,folder)
            r['category']=r['runs'][-1]['verdict']['category']='infrastructure_timeout'
            confirm_timeout(r,folder)

    def test_actual_pair_keeps_submission_distinct_from_credit(self):
        from research.cross_model_commit_reset import ROOT,KEY,source,TB
        from research.cross_model_terminal_timeout import check_terminal
        from research.cross_model_v1.exchange import analyze
        from research.cross_model_checkpoint import read
        from hashlib import sha256
        audit=read(ROOT/'commit-reset.json')
        self.assertEqual(sha256(TB.encode()).hexdigest(),audit['witness'])
        self.assertEqual(sha256(source(ROOT).encode()).hexdigest(),audit['observations']['observed']['source'])
        trial=KEY.replace('qwen-', 'deepseek-')
        data=read(ROOT/'training'/(trial+'.json'))
        info=analyze(data)
        final=sha256(data['submission'].encode()).hexdigest()
        check_terminal(info,final)
        self.assertEqual((info['requests'],info['actions'],info['tests']),(8,9,2))
        self.assertFalse(info['verified_repair'])
        for change in (dict(reward=0),dict(submitted=False),dict(source='other'),dict(category='pass')):
            with self.assertRaises(ValueError):
                check_terminal(dict(info,**change),final)

    def test_offline_witness_requires_one_clean_observation(self):
        from research.cross_model_banked_reset import observation
        expected = 'commit=1 retired=1 reads=1'
        line = 'OBS '+expected+'\n'
        clean = line+'Verilog $finish\n'
        self.assertEqual(observation(clean,expected),expected)
        for log in (line,clean+line,clean+'%Fatal',clean+'Assertion failed',clean+'%Error',
                    clean.replace('reads=1','reads=0')):
            with self.assertRaises(ValueError):
                observation(log, expected)

    def test_window_probe_keeps_misses_and_hits_separate(self):
        from research.cross_model_ready_window import ADDR,BASE,validate
        rows = [dict(address=a, idle='01', forced=['01','10'] if a>=BASE else ['01','11'],
                     active='timeout' if a>=BASE else '11') for a in ADDR]
        validate(rows, True)
        for wrong in (rows[:-1], rows[::-1], [dict(r,active='timeout') for r in rows],
                      [dict(r,forced=['01','11']) for r in rows]):
            with self.assertRaises(ValueError):
                validate(wrong, True)
        with self.assertRaises(ValueError):
            validate(rows, False)

    def test_first_sweep_probes_bind_unsubmitted_files(self):
        from research import cross_model_banked_reset as reset, cross_model_ready_window as ready
        from hashlib import sha256
        for module, report in ((reset, 'banked-reset.json'),(ready,'window-ready.json')):
            path = module.ROOT/'interruptions'/(module.KEY+'.json')
            receipt = module.read(path)
            evidence = module.read(module.ROOT/report)
            self.assertEqual(evidence['interruption'],module.sha(path))
            if module is reset:
                self.assertEqual(evidence['observations']['observed']['source'],
                                 sha256(reset.original(receipt).encode()).hexdigest())
                self.assertEqual(sha256(reset.BENCH.encode()).hexdigest(), evidence['witness'])
                self.assertIsNone(evidence['reward'])
            else:
                self.assertEqual(ready.sha(ready.BENCH), evidence['bench'])
                for name,source in ready.variants(receipt).items():
                    data = evidence['records'][name]
                    self.assertEqual(data['source'],sha256(source.encode()).hexdigest())
                    ready.validate(data['probes'],name=='observed')
            with self.assertRaises(ValueError):
                (reset.original if module is reset else ready.variants)(dict(receipt,submitted=True))
