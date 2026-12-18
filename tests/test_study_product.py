from copy import deepcopy
from unittest import TestCase
from research.phase_iii import reader, delivery


class Product(TestCase):
    def test_sparse_metadata(self):
        rows = [({'trial':'x'},{}),({'trial':'y','paired_start':'from'}, {})]
        self.assertEqual(reader.select(rows,['paired_start=from']),rows[1:])
        self.assertEqual(reader.select(rows,['paired_start=null']),[])
        with self.assertRaises(ValueError):
            reader.select(rows,['trial=missing','typo=condition'])

    def test_pre_dispatch(self):
        doc = delivery.v.read(delivery.ROOT/'generated/generated-0-5.json')
        z = reader.signals(doc)
        self.assertEqual((z['disposition'],z['public_checks'],z['attempted']),
                         ('interrupted',5,6))
        altered = deepcopy(doc)
        next(iter(altered['public'].values()))['evaluation_role'] = 'terminal'
        with self.assertRaises(ValueError):
            reader.signals(altered)

    def test_costs(self):
        rows = []
        for z in delivery.rows('generated'):
            doc = delivery.v.read(delivery.ROOT/'generated'/(z['trial']+'.json'))
            row = delivery.entry('generated',z,doc)
            row.update(reader.signals(doc))
            rows.append(row)
        report = reader.panels(rows)['all']
        self.assertEqual(report['public_checks'],51)
        self.assertEqual(report['tokens_per_solution'],round(1733755/3))
        self.assertEqual(report['dispositions'],dict(success=3,failure=10,unsubmitted=4,interrupted=1))
        self.assertIsNone(reader.panels([])['all']['tokens_per_repair'])


class JointSource(TestCase):
    def test_inherit_and_close(self):
        from research.phase_iii.lineage import reconcile
        def sample(name,group,parents,overlap=False):
            task = dict(task=name,keep_together=group,file='input.json')
            visible = {'spec.md':name,'input.json':'start'+name}
            edits = [dict(executed=overlap,action=dict(tool='edit',content='common'))]
            row = dict(trial=name,cohort='study',candidate=False,trace=edits,
                       submitted=False,source=None)
            return task,row,'current',visible,parents
        src = [sample('x','1',set(),True),sample('y','2',set(),True),
               sample('z','3',{'y'}),sample('k','4',set()),sample('a','2',set())]
        report,items = reconcile(src)
        self.assertEqual(report['groups_after'],2)
        self.assertEqual(report['detached'],[('z','y')])
        self.assertEqual(report['collisions'][0]['sessions'],2)
        self.assertEqual(items['z']['joint'],items['a']['joint'])
        self.assertNotEqual(items['x']['joint'],items['k']['joint'])
        with self.assertRaises(ValueError):
            reconcile(src+[src[0]])


class Followup(TestCase):
    def test_first_delivered_failure(self):
        from research.phase_iii import followup as f
        def event(i,status,delivered=True):
            return dict(executed=True,action_index=i,action=dict(tool='test'),
                        observation=dict(status=status),observation_delivered=delivered)
        row = dict(trial='a',family='f',activity='repair',object='obj',cohort='a',feedback='f',
                   submitted=True,untested=False,source=reader.digest('b'),tokens=2,repair=True,
                   disposition='success')
        trace = [event(1,'INVALID',False),event(2,'FAIL'),
                 dict(executed=True,action=dict(tool='edit',content='b')),
                 event(4,'PASS',False)]
        doc = dict(task=dict(deliverable='d'),initial=dict(d='a'),trace=trace)
        z = f.transition(row,doc)
        self.assertEqual((z['first'],z['response']),('FAIL','changed_PASS'))
        self.assertEqual(f.report([None,z],'activity')['FAIL']['total']['seen'],1)
        trace.insert(2,event(3,'FAIL'))
        self.assertEqual(f.transition(row,doc)['response'],'same')
        trace[2]['executed'] = False
        trace.pop()
        self.assertEqual(f.transition(row,doc)['response'],'no_next_result')
        row['source'] = reader.digest('a')
        with self.assertRaises(ValueError):
            f.transition(row,doc)
