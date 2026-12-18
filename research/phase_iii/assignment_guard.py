"""Admission amendment for previously frozen one-bit assignment interpreters."""
from pathlib import Path
from .exchange import v,require

PROFILE = 'assignment-lexical-1'
NAMES = ('policy.sv','decision.sv')


def allowed(raw):
    # Both are single XNOR operators in SystemVerilog. The old grammar already
    # rejects ~^ but lexes ^~ as XOR followed by unary complement.
    return b'^~' not in raw and b'~^' not in raw


def identity():
    return dict(profile=PROFILE,source=v.sha(Path(__file__)))


class Guard:
    def __init__(self,delegate,review,name):
        require(name in NAMES,'Not a one-bit assignment task')
        self.delegate = delegate
        self.review = review
        self.name = name

    def invalid(self,role,h):
        return dict(evaluation_role=role,source_sha256=h,reward=None,
                    verification_complete=False,category='invalid_submission',
                    rule=identity(),reason='xnor_outside_profile')

    def grade(self,path,dest,role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        raw = path.read_bytes()
        if allowed(raw):
            result = self.delegate.grade(path,dest,role)
            require((dest/self.name).read_bytes()==raw,'Changed submission')
        else:
            dest.mkdir()
            f = dest/self.name
            f.write_bytes(raw)
            result = self.invalid(role,v.sha(f))
            v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        require(role in ('public','terminal','heldout') and v.sha(dest/self.name)==h,
                'Wrong role or source')
        if allowed((dest/self.name).read_bytes()):
            return self.review(self.delegate,dest,role,h)
        result = self.invalid(role,h)
        require(v.read(dest/'result.json')==result,'Rejected expression drift')
        return result


def protect(meta,files,grader,replay):
    name = meta['deliverable']
    if name not in NAMES:
        return meta,files,grader,replay
    require(allowed(files[name].read_bytes()),'Ambiguous starter')
    return meta,files,Guard(grader,replay,name),Guard.replay
