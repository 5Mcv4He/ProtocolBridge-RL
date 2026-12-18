import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.phase_ii import intervention as r


class Intervention(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        self.files={}
        for name in ('spec.md','checker.sv'):
            self.files[name]=self.home/name
            self.files[name].write_text('initial')
        self.task=dict(task_id='fixture',deliverable='checker.sv',profile='finite')
        self.inputs=[]
        self.roles=[]

    def grade(self,file,dest,role):
        self.roles.append(role)
        dest.mkdir()
        result=dict(reward=1,category='pass',source_sha256=r.sha(file),private='NOT_PUBLIC')
        r.save(dest/'result.json',result)
        return result

    def send(self,i,body,timeout):
        self.assertNotIn('NOT_PUBLIC',json.dumps(body))
        self.inputs.append(body)
        name=self.task['deliverable']
        batch=[[('read',dict(file='spec.md')),('read',dict(file=name))],
               [('test',{})],[('edit',dict(file=name,content='new'))],
               [('test',{})],[('edit',dict(file=name,content='initial'))],
               [('submit',{}),('test',{})]][i-1]
        calls=[dict(type='function',id=f'{i}-{j}',function=dict(name=n,arguments=json.dumps(a)))
               for j,(n,a) in enumerate(batch)]
        answer=dict(id=str(i),model='fixture',usage=dict(prompt_tokens=2,completion_tokens=1,total_tokens=3),
                    choices=[dict(finish_reason='tool_calls',message=dict(role='assistant',tool_calls=calls))])
        r.save(self.home/f'api-{i:02d}.json',dict(request=body,response=answer))
        return answer

    def trial(self,limits):
        return r.execute(self.home,self.task,self.files,self.grade,limits,self.send)

    def test_feedback_bound_and_replay(self):
        limits=r.Limits(1,True)
        s=self.trial(limits)
        self.assertEqual(self.roles,['public','terminal','heldout'])
        self.assertEqual(s.tests,1)
        self.assertEqual(s.trace[4]['observation']['reason'],'test_budget_exhausted')
        obs=[json.loads(x['messages'][-1]['content'])['workspace'] for x in self.inputs[2:]]
        self.assertEqual([x['current_public_result'] for x in obs],['PASS',None,None,'PASS'])
        self.assertEqual(obs[-1]['current'],obs[0]['last_passing'])
        self.assertEqual(obs[0]['requests_left'],18)
        def replay():
            return r.audit(self.home,self.task,self.files,None,
                           lambda _,d,role,h:r.read(d/'result.json'),limits)
        self.assertEqual(replay()['tokens'],18)
        f=self.home/'api-04.json'
        msg=r.read(f)
        msg['request']['messages'][-1]['content']='spoofed'
        r.save(f,msg)
        with self.assertRaises(ValueError):
            replay()

    def test_no_extra_prompt(self):
        s=self.trial(r.arm(2,'B'))
        self.assertNotIn('workspace',s.trace[1]['observation'])
        self.assertEqual(s.max_tests,4)

    def test_request_cap(self):
        s=self.trial(r.Limits(2,True,requests=2,output=501))
        self.assertFalse(s.submitted)
        self.assertEqual(self.inputs[0]['max_tokens'],501)
        self.assertEqual(r.read(self.home/'stop.json')['reason'],'request_limit')

    def test_compile_cap(self):
        s=self.trial(r.Limits(3,False,public_compiles=1))
        self.assertEqual(self.roles,['public'])
        self.assertFalse(s.submitted)
        self.assertEqual(r.read(self.home/'stop.json')['reason'],'compile_limit')

    def test_no_new_request_beyond_token_limit(self):
        self.assertFalse(self.trial(r.Limits(2,True,token_stop=3)).submitted)
        self.assertEqual(len(self.inputs),1)
        for arg in (True,0,20):
            with self.assertRaises(ValueError):
                r.Limits(arg,False)
