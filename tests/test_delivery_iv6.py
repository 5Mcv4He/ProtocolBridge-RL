from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from research.phase_iv6 import ansi, delivery


class Reconcile(unittest.TestCase):
    def test_source_matched_terminal_only(self):
        public = dict(stage='live public', tool='VCS', logs=['compile'],source='prior')
        terminal = dict(public, stage='live terminal',source='submitted')
        row = dict(study_role='field_calibration',submitted=True,
                   source='submitted',task='task',industrial_jobs=[public])
        current = dict(row,industrial_jobs=[public,terminal])
        summary = delivery.instruments([row,current,dict(current)])
        self.assertEqual(summary['submitted'],3)
        self.assertEqual(summary['terminal_trials'],2)
        self.assertEqual(summary['terminal_files'],1)
        self.assertEqual(summary['log_counts'],{'live public VCS':3,'live terminal VCS':2})
        with self.assertRaises(ValueError):
            delivery.instruments([dict(current,source='wrong')])

    def test_compile_only_identity(self):
        banner = '   Version V-123_Full64 -- DATE\n'
        ansi.compiler(banner,dict(vcs='V-123'))
        for bad in ('',banner+banner,banner.replace('123','124'),'unexpected '+banner):
            with self.assertRaises(ValueError):
                ansi.compiler(bad,dict(vcs='V-123'))

    def test_corrupted_input_does_not_create_report(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            delivery.freeze(base/'manifest.jsonl',[dict(ledger='0'*64)])
            (base/'ledger.jsonl').write_text('{}\n')
            with self.assertRaises(ValueError):
                delivery.publish(base,base/'report','0'*64)
            self.assertFalse((base/'report').exists())

    def test_incident_is_public_only(self):
        from research.phase_iv6 import field,field_stop
        root = field.ROOT/'material'
        index = '6bd8aa2f4b2877b03580b2a92f32947b84b7a1b750a71ee29c156617879c0790'
        logs = 'cadca6483fed55512db10b826604d1a01735c105966a3ab3b6be46125cfd3d6a'
        events = list(field.jobs(root,root/'index.jsonl',index,root/'material-jobs.jsonl',logs))
        self.assertEqual(sum(j['role']=='terminal' for _,j,_ in events),88)
        self.assertEqual(sum(j['role']=='public' for _,j,_ in events),161)
        self.assertEqual(sum(j['seconds'] is None for _,j,_ in events),1)
        stop, = [(j,s) for _,j,s in events if j['trial']==field_stop.TRIAL]
        self.assertFalse(stop[0]['delivered'])
        self.assertEqual(stop[0]['role'],'public')
        self.assertEqual(stop[1],['compile','simulation'])
        self.assertEqual(sum('simulation' in s for _,_,s in events),238)
        self.assertEqual(sum('compile' in s for _,_,s in events),249)
        doc, = field.read(root/'interruption.jsonl')
        slot = doc['slot']
        item = dict(file=doc['task']['deliverable'])
        seen = set()
        record = field_stop.replay(doc,slot,item,seen)
        self.assertFalse(record['reviewed'] or record['submitted'])
        self.assertIsNone(record['reward'])
        self.assertEqual((len(seen),record['tokens']),(3,7975))
        with self.assertRaises(ValueError):
            field_stop.replay(doc,slot,item,seen)
