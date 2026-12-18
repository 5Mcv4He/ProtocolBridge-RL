"""Exploration profile. Public editing utilities outside the frozen four-arm experiment."""
import difflib
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from environment.native_tools.controller_v2 import strict_object
from .intervention import api, sha, save, require

EXTRA={
    'history':'Show revision numbers, content digests and public tests. Revision 0 is the starter.',
    'diff':'Compare an earlier revision with the current file.',
    'restore':'Replace the current file with an earlier revision. Does not run tests or submit.',
    'lint':'Check queue.sv with the open compiler. This is not a functional test.',
}


def tools(name, lint=False):
    result=api.tools(name)
    for tool,help_text in EXTRA.items():
        if tool=='lint' and not lint:
            continue
        args={'revision':dict(type='integer',minimum=0)} if tool in ('diff','restore') else {}
        schema=dict(type='object',properties=args,required=list(args),additionalProperties=False)
        result.append(dict(type='function',function=dict(name=tool,description=help_text,parameters=schema)))
    return result


def queue_lint(content, prefix=None):
    """For reviewed spool sources on a trusted host. No execution or private harness."""
    from task_families.uart_spool_v1.generate import policy
    if policy(content):
        return 'INVALID'
    cmd=['iverilog'] if prefix is None else [prefix.resolve()/'bin/iverilog','-B',prefix.resolve()/'lib/ivl']
    with TemporaryDirectory() as d:
        (Path(d)/'queue.sv').write_bytes(content.encode())
        run=subprocess.run(cmd+['-g2012','-s','spool','-tnull','queue.sv'],timeout=10,cwd=d,
                           stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        if not run.returncode:
            return 'ELABORATED'
        if b'queue.sv:' in run.stderr and (b'syntax error' in run.stderr or b'error:' in run.stderr):
            return 'DIAGNOSTIC'
        return 'UNKNOWN'


class Bench(api.Controller):
    """Attach to a fresh state-enabled session. Only same-session revisions are accessible."""
    def __init__(self,session,lint=None):
        require(session.limits.status and not session.actions and session.max_tests<=session.limits.public_compiles,'Fresh version-aware session required')
        super().__init__(session,session.limits.requests)
        require(lint is None or session.filename=='queue.sv','Unsupported lint domain')
        self.lint=lint
        self.sources={0:self.editable.read_bytes()}
        self.checks=0
        self.definitions=tools(session.filename,lint is not None)
        save(session.out/'profile.json',dict(name='public-history-1',tools=self.definitions))

    @property
    def editable(self):
        return self.session.work/self.session.filename

    def dispatch(self,packet):
        s=self.session
        if packet.get('kind')=='model_request':
            reply=super().dispatch(packet)
            if not reply['stop']:
                s.request=packet['request_index']
            return reply
        require(not s.done,'Session closed')
        name=packet.get('name')
        if not isinstance(name,str) or name not in EXTRA:
            reply=super().dispatch(packet)
            if name=='edit' and self.calls[-1]['executed']:
                self.sources[s.actions]=self.editable.read_bytes()
            return reply
        key=packet.get('call_id')
        require(set(packet)=={'kind','call_id','arguments','name'} and packet['kind']=='tool_request'
                and isinstance(key,str) and 0<len(key)<=256 and key not in self.ids,'Bad call')
        self.ids.add(key)
        try:
            args=strict_object(packet['arguments'])
        except (ValueError,TypeError):
            args=None
        reason=None
        needs_revision=name in ('diff','restore')
        rev=args.get('revision') if args else None
        before=self.editable.read_bytes()
        if args is None or set(args)!=({'revision'} if needs_revision else set()):
            reason='argument_shape'
        elif s.read!={'spec.md',s.filename}:
            reason='read_both_first'
        elif needs_revision and (type(rev) is not int or rev not in self.sources):
            reason='unknown_revision'
        elif name=='lint' and not self.lint:
            reason='unavailable'
        elif name=='lint' and s.max_tests+self.checks>=s.limits.public_compiles:
            reason='compile_limit'
        action=dict(tool=name,**args) if not reason else {}
        record={'status':'REJECTED','reason':reason} if reason else {'status':'OK'}
        if not reason:
            if name=='history':
                record['revisions']={str(i):sha256(b).hexdigest() for i,b in self.sources.items()}
            elif name=='diff':
                diff=''.join(difflib.unified_diff(self.sources[rev].decode().splitlines(True),
                             before.decode().splitlines(True),fromfile=str(rev),tofile='current'))
                record.update(diff=diff[:4096],truncated=len(diff)>4096)
            elif name=='lint':
                self.checks+=1
                try:
                    record['diagnostic']=self.lint(before.decode())
                    require(record['diagnostic'] in ('INVALID','ELABORATED','DIAGNOSTIC','UNKNOWN'),'Lint')
                except Exception:
                    record={'status':'ENV_ERROR','category':'lint_unavailable'}
            elif name=='restore':
                self.editable.write_bytes(self.sources[rev])
                self.sources[s.actions+1]=self.sources[rev]
                s.edits+=1
                (s.out/('candidate-%02d'%(s.actions+1)+self.editable.suffix)).write_bytes(self.sources[rev])
        s.actions+=1
        s.done=s.actions>=s.max_actions
        current=sha(self.editable)
        history=[dict(action=x['action_index'],revision=x['observation']['source_sha256'],
                      result=x['observation']['status']) for x in s.trace
                 if x['executed'] and x['action']['tool']=='test']
        state=dict(current=current,last_tested=history[-1]['revision'] if history else None,
                   last_passing=next((t['revision'] for t in reversed(history) if t['result']=='PASS'),None),
                   current_public_result=next((t['result'] for t in reversed(history)
                                               if t['revision']==current),None),
                   actions_left=s.max_actions-s.actions,tests_left=s.max_tests-s.tests,
                   requests_left=s.limits.requests-s.request,public_history=history)
        obs=dict(record,workspace=state,source_sha256=current)
        s.trace.append(dict(action_index=s.actions,action=action,executed=not reason,
                            observation=obs,observation_delivered=False))
        save(s.out/'trace.json',s.trace)
        text=json.dumps(obs,ensure_ascii=False,separators=(',',':'))
        self.calls.append(dict(request=dict(packet,arguments=args),raw_arguments=packet['arguments'],
                        observation=obs,observation_text_sha256=sha256(text.encode()).hexdigest(),
                        action_index=s.actions,executed=not reason,transport_returned=False,
                        model_receipt_confirmed=False))
        save(s.out/'native-calls.json',self.calls)
        return dict(call_id=key,observation=obs,stop=s.done or obs['status']=='ENV_ERROR')
