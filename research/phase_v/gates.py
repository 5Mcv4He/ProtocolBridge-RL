"""Qualify a family against a common source policy, two simulators and a separate pin oracle."""
from dataclasses import dataclass
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require, read
from verification_components.rtl_interface_v1 import ports


@dataclass(frozen=True)
class Gate:
    Grade: type
    boundary: object

    @property
    def design(self):
        return self.Grade.design

    def examples(self,stages=None):
        design,score,Grade = self.design,self.Grade.steps,self.Grade
        stages = tuple(score.STAGES) if stages is None else stages
        for c in design.objects():
            grade = Grade(c)
            controls = {k:c.source(k) for k in design.LEGAL+design.STARTS[2:]}
            if c.observer:
                for b,label in enumerate(('silent','constant')):
                    controls[label] = c.header+f'assign bad = {b};\nendmodule\n'
            for stage in stages:
                m = score.material(c,stage)
                for kind,source in controls.items():
                    require(not grade.policy(source),'Source outside approved subset')
                    rtl = ports.strip_comments(source)
                    info = dict(task=c.name,control=kind,stage=stage,spec=fingerprint(c.spec()),
                                source=fingerprint(rtl),bench=fingerprint(m[0]),
                                vectors=fingerprint(m[1]),length=m[2])
                    yield info,m,rtl


    def verify(self,info,result):
        if info['control'] in self.design.LEGAL:
            require(observation(result)==dict(status='pass',observations=info['length']),
                    'Incomplete positive control')
        else:
            require(result['status']=='counterexample' and result['check']=='pins' and
                    0<=result['index']<info['length'] and result['actual']!=result['expected']
                    and set(result['actual'])<={'0','1'}, 'No determinate counterexample')
            if info['control'] in ('silent','constant'):
                require(result['actual']==str(int(info['control']=='constant')),'Unexpected alarm')
            else:
                self.boundary(info,result)


    def run(self,prefix):
        for info,mat,rtl in self.examples():
            result = challenge.simulate(prefix,mat,rtl)
            self.verify(info,result)
            yield dict(info,**result)


    def audit(self,opened,industrial,prefix=None,replay=False):
        terminal = {}
        for (info,mat,src),r in zip(self.examples(),read(opened),strict=True):
            require(info.items()<=r.items(),'Control input drift')
            self.verify(info,r)
            if replay:
                require(observation(challenge.simulate(prefix,mat,src))==observation(r),'Replay drift')
            if info['stage']=='terminal':
                terminal[r['task'],r['control']] = r
        for row in read(industrial):
            peer = terminal.pop((row['task'],row['control']))
            require(all(row[k]==peer[k] for k in ('stage','bench','source','vectors','length','spec'))
                    and all(row[k+'_exit']==0 and row[k+'_seconds']>0 and len(row[k+'_sha256'])==64
                            for k in ('compile','run')) and observation(row)==observation(peer),
                    'Cross-tool divergence')
        require(not terminal,'Missing industrial checks')
