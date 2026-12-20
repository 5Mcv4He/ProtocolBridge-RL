"""Isolate a source-subset restriction without overwriting the original FIR policy."""
from pathlib import Path
import re
from .edges import EdgeGrade, design, ports, score, challenge, observation, fingerprint, v
from .coverage import require


class ConversionGrade(EdgeGrade):
    method = 'fir-conversions-1'

    @classmethod
    def identity(cls):
        return dict(super().identity(), **{'research/phase_iv6/casts.py':v.sha(Path(__file__))})

    def policy(self,text):
        if self.c.family!='saturating_fir':
            raise ValueError('Wrong profile')
        if len(text)>24000 or not text.isascii():
            return 'size'
        clean = ports.strip_comments(text)
        # Only recognize standalone integral casts in the body. The mask is
        # used for validation only. Never rewrite the submitted simulation.
        head,sep,body = clean.partition(';')
        masked = re.sub(r'(?<![\w$])\$(signed|unsigned)(?=\s*\()',r'_\1',body)
        return super().policy(head+sep+masked)


def compare(doc,prefix):
    slot = doc['slot']
    profile = next(p for p in design.targets() if p.name==slot['task'])
    src = doc['submission']
    old = EdgeGrade(profile)
    new = ConversionGrade(profile)
    require(slot['spec']==fingerprint(profile.spec()) and slot['verifier']==v.api.digest(old.files)
            and doc['audit']['source']==fingerprint(src) and doc['audit']['reward'] is None
            and doc['terminal']['category']=='invalid_submission'
            and old.policy(src)=='construct' and not new.policy(src), 'Unrelated rejection')
    result = {}
    for role in ('public','terminal'):
        mat = score.material(profile,role)
        obs = observation(challenge.simulate(prefix,mat,ports.strip_comments(src)))
        require(obs['status'] in ('counterexample','pass','compile_error'),'Unresolved simulation')
        result[role] = dict(bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),**obs)
    return dict(trial=slot['trial'],source=fingerprint(src),profile=v.api.digest(new.files),**result)
