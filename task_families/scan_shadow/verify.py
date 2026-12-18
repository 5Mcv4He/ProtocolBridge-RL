"""Bounded RTL source profile and physical-edge checking for scan targets."""
import re
from pathlib import Path

from research.phase_ii import intervention as v, challenge
from research.phase_ii.audit import require, fingerprint
from task_families.sampled_cell.session import stable
from verification_components.rtl_interface_v1 import ports
from . import steps, design

BLOCK = set("""
module macromodule endmodule primitive endprimitive config endconfig class interface program
initial final force release import export package typedef generate endgenerate genvar
task function automatic bind defparam assign_deassign deassign return fork join wait
forever always_latch do while for repeat foreach rand randcase specify specifyend
assert assume cover covergroup clocking time real realtime string file event
tran tranif0 tranif1 rtran rtranif0 rtranif1 pullup pulldown alias disable
""".split())


def policy(text):
    if len(text)>24000 or not text.isascii():
        return 'size'
    # Reject preprocessing and calls before comment handling. Bare comment
    # text is allowed. Re-emit only the comment-stripped form we inspected.
    clean = ports.strip_comments(text)
    if re.search(r"[^a-zA-Z0-9_ \t\r\n()\[\]{}:;,+\-*/%&|^!~?=<>'@]",clean):
        return 'construct'
    if '::' in clean or re.search(r'\(\*(?!\))|\*\*',clean):
        return 'construct'
    if ports.compare(clean,design.HEADER):
        return 'interface'
    core = clean.split(';',1)[1]
    if not re.search(r'\bendmodule\s*$',core):
        return 'module'
    body = core[:core.rfind('endmodule')]
    if BLOCK.intersection(re.findall('[A-Za-z_][A-Za-z0-9_]*',body)):
        return 'construct'
    if re.search(r'\b[0-9]{6,}\s*:',body):
        return 'declaration'
    return None


def identity():
    files = [Path(p.__file__) for p in (steps,design,ports,challenge)]
    files += [Path(__file__),Path(__file__).with_name('scan.sv')]
    return {str(p.relative_to(Path(__file__).parents[2])):v.sha(p) for p in files}


class Grader:
    def __init__(self,c,prefix=None):
        self.c,self.prefix = c,prefix
        self.files = identity()

    def evaluate(self,path,role):
        require(role in ('public','terminal','heldout') and self.files==identity(),'Changed evaluator')
        base = dict(task_id=self.c.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='scan-shadow-1',verifier=self.files)
        text = path.read_bytes().decode('utf8')
        reason = policy(text)
        if reason:
            return dict(base,reward=None,category='invalid_submission',reason=reason,
                        verification_complete=False)
        material = steps.material(self.c,role)
        rtl = ports.strip_comments(text)
        obs = challenge.simulate(self.prefix,material,rtl)
        what = obs['status']
        require(what in ('pass','counterexample','compile_error'),'Inconclusive simulation')
        success = what=='pass'
        return dict(base,reward=int(success),verification_complete=success,observation=obs,
                    category='transition_mismatch' if what=='counterexample' else what,
                    bench=fingerprint(material[0]),vectors=fingerprint(material[1]),emitted=fingerprint(rtl))

    def grade(self,path,dest,role):
        dest.mkdir()
        src = dest/'target.sv'
        src.write_bytes(path.read_bytes())
        r = self.evaluate(src,role)
        v.save(dest/'result.json',r)
        return r

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'target.sv',role)),
                'Receipt drift')
        return r
