"""Isolated public feedback arm for the specific deletion and order-repair pilots."""
import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from environment.artifact_task.session_v4 import Session, save, sha
from environment.native_tools.package_batch import evidence_files
from research.cross_model_v1 import feedback, repair, transport
from research.cross_model_v1.episode import read
from research.cross_model_v1.transport import digest, require

BASE = Path('experiments/cross-model-v1')


class Explained(Session):
    """Use the public result in memory. No reference, fault variant or held-out lookup."""
    def __init__(self,task,work,out,grader,max_actions=20,max_tests=4):
        require(task['task_id'] in (repair.KEY,repair.PARENT.name) and task['deliverable']=='tests.json',
                'Different reduction objective')
        self.explanation=None
        def checked(path,destination,role):
            result=grader(path,destination,role)
            if role=='public' and result.get('category') in ('invalid_submission','insufficient_detection'):
                self.explanation=feedback.hint(path.read_bytes(),result)
            return result
        super().__init__(task,work,out,checked,max_actions,max_tests)

    def handle(self,action):
        self.explanation=None
        result=super().handle(action)
        if self.explanation is not None and result.get('status') in ('INVALID','FAIL'):
            require(result['source_sha256']==self.explanation['source_sha256']
                    and self.trace[-1]['observation'] is result and self.trace[-1]['executed'],
                    'Unbound explanation')
            result['input_check']=self.explanation
            save(self.out/'trace.json',self.trace)
        return result


def probe(meta, files, candidate, receipt, provider, cls):
    """One scripted request per action and a final stop. Cached grade is for replay only."""
    artifact=meta['deliverable']
    actions=[('read',dict(file='spec.md')),('read',dict(file=artifact)),
             ('edit',dict(file=artifact,content=candidate.decode())),('test',{})]
    requests=[]
    def exchange(i,body,timeout):
        requests.append(digest({k:v for k,v in body.items() if k not in
                                ('model','enable_thinking','thinking')}))
        if i==5:
            require(body['messages'][-1]['role']=='tool' and
                    json.loads(body['messages'][-1]['content'])==session.trace[-1]['observation'],
                    'Observation missing in next request')
            return dict(model='fixture',id='fixture',choices=[dict(finish_reason='stop',message=dict(role='assistant'))])
        name,fields=actions[i-1]
        call=dict(id='call-'+str(i),type='function',function=dict(name=name,arguments=json.dumps(fields)))
        return dict(model='fixture',id='fixture',choices=[dict(finish_reason='tool_calls',message=dict(role='assistant',tool_calls=[call]))])
    def recorded(path,dest,role):
        require(role==receipt['evaluation_role']=='public' and sha(path)==receipt['source_sha256'],
                'Unmatched archived public result')
        return receipt
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name,path in files.items():
            (root/name).write_bytes(path.read_bytes())
        session=cls(meta,root,root/'session',recorded)
        stop=transport.solve(session,provider,exchange)
        require(stop=='stop' and len(requests)==5 and session.actions==4 and session.tests==1
                and all(t['executed'] and t['observation_delivered'] for t in session.trace),
                'Public interaction incomplete')
        return requests,session.trace[-1]['observation']


def audit(origin,bindings):
    old=read(BASE/'feedback-analysis.json')
    require(old['source']==sha(feedback.__file__) and set(bindings)=={'compat','order'},
            'Changed feedback source or arms')
    matched={}
    for name,(meta,files,grader,replay) in bindings.items():
        folder=origin/('deepseek-'+name)
        require(read(folder/'completion.json')['evidence_files']==evidence_files(folder)
                and feedback.audit(folder)==old['results'][name],'Changed pilot')
        parent=repair.PARENT
        if name=='order':
            original,spec,initial=repair.material(origin/'deepseek-compat')
            require(meta==original,'Different order objective')
        else:
            require(meta['task_id']==parent.name,'Different initial task')
            spec=(parent/'spec.md').read_bytes()
            initial=(parent/'workspace/tests.json').read_bytes()
        require(files['spec.md'].read_bytes()==spec and files['tests.json'].read_bytes()==initial,
                'Changed visible start')
        for obs in old['results'][name]:
            path=folder/'session'/('public-%02d'%obs['action'])
            data=(path/'candidate.json').read_bytes()
            receipt=replay(grader,path,'public',sha256(data).hexdigest())
            require(receipt==read(path/'result.json'),'Unverified observation')
            arms=[]
            for cls in (Session,Explained):
                a,b=[probe(meta,files,data,receipt,p,cls) for p in transport.MODELS]
                require(a==b,'Provider-specific prompt difference')
                arms.append(a)
            (a,x),(b,y)=arms
            require(a[:4]==b[:4] and a[4]!=b[4] and y==dict(x,input_check=obs['offline_only']),
                    'Unexpected public difference')
            matched[name+'-'+str(obs['action'])]=dict(source=sha(path/'candidate.json'),
                    public=obs['public_receipt'],plain=a[4],enriched=b[4])
    require(len(matched)==8,'Missing public case')
    return dict(scope='Scripted request reconstruction. No new service calls or historical delivery.',
                source=sha(__file__),inputs=sha(BASE/'feedback-analysis.json'),tests=matched)
