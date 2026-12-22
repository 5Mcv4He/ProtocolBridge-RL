"""Focused control after the common-input intervention hid discontinuity errors."""
import sys

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import digest, read, require
from verification_components.rtl_interface_v1 import ports
from task_families.sample_history import design as all_devices
from task_families.sample_history.status import Grade, material, timebase, common
from . import sample_entry as parent
from .channels import Bank


class design:
    STARTS = all_devices.STARTS

    @staticmethod
    def objects():
        return (p for p in all_devices.objects() if p.device==timebase)


def examples():
    for c in design.objects():
        other = next(p for p in design.objects() if c.mode!=p.mode and c.observer==p.observer)
        mat = material(c,'public')
        require(mat==material(other,'public') and mat[2]==common.material(c,'public')[2],
                'Changed public comparison or cycle budget')
        for role in ('terminal','heldout'):
            require(material(c,role)==common.score.material(c,role),'Changed strict test')
        for k in (*all_devices.LEGAL,*design.STARTS[2:],'opposite'):
            text = other.source('primary') if k=='opposite' else c.source(k)
            require(not Grade(c).policy(text), 'Source restriction')
            rtl = ports.strip_comments(text)
            info = dict(task=c.name,control=k,spec=fingerprint(c.spec()),stage='public',
                        source=fingerprint(rtl),bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),length=mat[2])
            yield info,mat,rtl


def verify(info,r):
    if info['control'] in (*all_devices.LEGAL,'opposite'):
        require(observation(r)==dict(status='pass',observations=info['length']), 'Policy leak')
    else:
        require(r['status']=='counterexample' and r['check']=='pins' and set(r['actual'])<={'0','1'},
                'Not a functional rejection')
        if info['control'] in ('shared','rewrite'):
            require(r['index']==info['length']-1,'Not the intended last sample')
            if 'scoreboard' in info['task']:
                require((r['expected'],r['actual'])==('1','0'),'Wrong alarm')
            else:
                require((r['expected'][:2],r['actual'][:2])==('01','10'),'Wrong status')


def run(prefix):
    for info,mat,src in examples():
        r = challenge.simulate(prefix,mat,src)
        verify(info,r)
        yield dict(info,**r)


class StatusBank(Bank):
    def receipts(self):
        return [parent.DATA/('status-'+x+'.jsonl') for x in ('open','vcs')]

    def audit(self,prefix=None,replay=False):
        parent.DEVICES.audit(prefix,replay)
        a,b = self.receipts()
        require((digest(a),digest(b))==(self.opened,self.industrial),'Changed status checks')
        for (info,_,_),x,y in zip(examples(),read(a),read(b),strict=True):
            require(info.items()<=x.items() and info.items()<=y.items() and
                    y['compile_exit']==y['run_exit']==0 and observation(x)==observation(y),'Control drift')
            verify(info,x)
        if replay:
            for x,y in zip(run(prefix),read(a),strict=True):
                require(observation(x)==observation(y),'Reproduction failed')

    def catalog(self):
        base = {s['task']+':'+s['origin']:(i,s) for i,s,_ in parent.DEVICES.catalog()}
        for item,slot,job in super().catalog():
            old,q = base[slot['task']+':'+slot['origin']]
            require(all(slot[k]==q[k] for k in ('spec','initial','limits','feedback')),
                    'Unmatched public comparison')
            yield dict(item,partition='feedback_control',parent_config=old['config']),slot,job


BANK = StatusBank(sys.modules[__name__],'status','091c6e899bd7301d1aa3c849dc13155a30e83012c5513860f963c56df1df11a7','50cdc2b206c98687627ad3ec492fecbd33320ed659b1ce497504864bf26ff60e')
