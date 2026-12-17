"""Local repair lab for an interrupted AHB proposal. No model calls or reward changes."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_v1.episode import start, save
from research.cross_model_ready import ROOT, read, require, sha

TRIAL = 'qwen-6b4e409d818d125280bd-03'
SOURCE = 'bd4b2e487cf7581098e9a4f19f9973f01bc36e6f58348f28e9dab5819c552700'
BENCH = Path(__file__).with_suffix('.sv')
SITES = ('S_IDLE', 'S_ACCESS', 'S_ERR2')
ADDRESSES = (0x80000000, 0x80000004, 0x8000001c, 0x80000020)
SPEC = """Repair the address acceptance loop in bridge.sv. Only the three READY
assignments immediately inside if (ap_req) may change, to a one-bit binary literal.
A selected, active address must be accepted without withdrawing READY while
idle or completing a successful read or the second ERROR cycle. This also holds
for an unmapped address. Preserve the response to the previous transfer. Support
consecutive aligned word reads at the low and high mapped addresses after a read,
APB error or address miss. The finite lab checks stability and these read sequences
only. It does not certify the full bridge."""


def initial(row):
    last = row['trace'][-1]
    edits = [e['action']['content'] for e in row['trace']
             if e['executed'] and e['action']['tool']=='edit']
    require(row['trial']==TRIAL and row['task']['task_id']=='a2p_bank_high_word_v1'
            and len(edits)==1 and sha256(edits[0].encode()).hexdigest()==row['candidate']==SOURCE
            and row['reward'] is None and row['submitted'] is False
            and last['action']['tool']=='test' and last['executed'] and not last['observation_delivered']
            and last['observation']['source_sha256']==SOURCE
            and last['observation']['category']==row['category']=='infrastructure_timeout',
            'Expected the interrupted third session')
    return edits[0]


def variants(source):
    require(sha256(source.encode()).hexdigest()==SOURCE, 'Changed original proposal')
    offsets = [m.end()-1 for m in re.finditer(r"if \(ap_req\) begin\s+hreadyout = 1'b0", source)]
    require(len(offsets)==3 and all(source.index(k+': begin')<p<source.index('endcase',p)
                                   for k,p in zip(SITES,offsets)), 'Changed edit sites')
    result = {}
    for mask in range(8):
        chars = list(source)
        for bit, offset in enumerate(offsets):
            if mask & (1<<bit):
                chars[offset] = '1'
        result[mask] = ''.join(chars)
    return result


TASK = dict(task_id='ahb_ready_sites_repair_v1', deliverable='bridge.sv', public_tests=4)
WAITS = dict(public=(0,), terminal=(0,1,7), heldout=(2,4,6))


def check(candidate, source, compiler, runtime, role='terminal'):
    require(role in WAITS, 'Unknown phase')
    require(candidate in variants(source).values(), 'Outside edit scope')
    with TemporaryDirectory() as tmp:
        rtl = Path(tmp)/'bridge.sv'
        rtl.write_bytes(candidate.encode())
        subprocess.run([*compiler,'-g2012','-s','ready_sites','-o','sim',BENCH.resolve(),rtl],
                       cwd=tmp,timeout=15,capture_output=True,check=True)

        def observe(*args):
            proc = subprocess.run([*runtime,'sim',*args],cwd=tmp,text=True,check=True,
                                  timeout=3,capture_output=True)
            return [s.split() for s in proc.stdout.splitlines() if s.startswith(('PROBE ','PIN_OK'))]

        unstable = []
        for i, site in enumerate(SITES):
            for address in ADDRESSES:
                row, = observe(f'+probe={i}',f'+addr={address:x}')
                require(row[:3]==['PROBE',str(i),'1'] and len(row)==4 and row[3] in ('0','1'),
                        'Incomplete forced observation')
                if row[3]=='0':
                    unstable.append([site, address])
        # The high input returned low and the low input returned high.
        # Do not launch an oscillating simulation or count a timeout as a rejection.
        sequences = []
        if not unstable:
            for phase in range(3):
                for wait in ((0,) if phase==2 else WAITS[role]):
                    for successor in ADDRESSES[1:3]:
                        require(observe(f'+phase={phase}',f'+waits={wait}',f'+next={successor:x}')
                                ==[['PIN_OK']], 'Incomplete pin sequence')
                        sequences.append([phase,wait,successor])
        return dict(source=sha(rtl), unstable=unstable, pin_sequences=sequences)


def material(root, folder):
    source = initial(read(root/'interruptions'/(TRIAL+'.json')))
    folder.mkdir()
    spec = folder/'spec.md'
    rtl = folder/'bridge.sv'
    spec.write_text(SPEC)
    rtl.write_bytes(source.encode())
    return {p.name:p for p in (spec, rtl)}


class Grader:
    def __init__(self, root, compiler, runtime):
        self.source = initial(read(root/'interruptions'/(TRIAL+'.json')))
        self.compiler, self.runtime = compiler, runtime
        self.allowed = {s.encode():s for s in variants(self.source).values()}

    def grade(self, src, out, role):
        require(role in WAITS, 'Unknown phase')
        data = src.read_bytes()
        digest = sha256(data).hexdigest()
        record = dict(source_sha256=digest, evaluation_role=role, category='invalid_submission',
                      verification_complete=False, reward=None)
        if data in self.allowed:
            report = check(self.allowed[data], self.source, self.compiler, self.runtime, role)
            require(report['source']==digest, 'Simulation source mismatch')
            ok = not report['unstable']
            require(len(report['pin_sequences']) == (4*len(WAITS[role])+2 if ok else 0),
                    'Incomplete observations')
            record.update(report, verification_complete=True, reward=int(ok),
                          category='pass' if ok else 'protocol_timing_error')
        require(sha(src)==digest, 'Changed during grading')
        out.mkdir()
        save(out/'result.json', record)
        return record


def exercise(root, compiler, runtime):
    # Direct controller actions. Nothing here is a model response or training trace.
    grader = Grader(root, compiler, runtime)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        files = material(root, folder/'starter')
        session = start(folder, TASK, files, grader.grade)
        for name in files:
            require(session.handle(dict(tool='read', file=name))['content']==files[name].read_text(),
                    'Changed initial file')
        edits = variants(grader.source)
        tests = [session.handle(dict(tool='test'))]
        for content in [edits[1], edits[7]+' ', edits[7]]:
            session.handle(dict(tool='edit', content=content))
            tests.append(session.handle(dict(tool='test')))
        require([x['status'] for x in tests]==['FAIL','FAIL','INVALID','PASS'], 'Wrong feedback')
        submit = session.handle(dict(tool='submit'))
        require(session.handle(dict(tool='test')).get('reason')=='episode_closed', 'Still open')
        final = session.finalize(True)
        held = grader.grade(session.out/'submission/bridge.sv',folder/'reserved','heldout')
        require(submit['source_sha256']==tests[-1]['source_sha256']==final['source_sha256']
                ==held['source_sha256'] and final['reward']==held['reward']==1, 'Wrong final file')
        return dict(scripted=True, tests=tests, final=final, heldout=held)


def run(root, compiler, runtime):
    path = root/'interruptions'/(TRIAL+'.json')
    source = initial(read(path))
    rows = {}
    for mask, text in variants(source).items():
        row = check(text, source, compiler, runtime)
        expected = [[k,a] for i,k in enumerate(SITES) if not mask & (1<<i) for a in ADDRESSES]
        require(row['unstable']==expected and len(row['pin_sequences'])==(14 if not expected else 0),
                'Unexpected repair result')
        rows[str(mask)] = row
    return dict(interruption=sha(path), bench=sha(BENCH), spec=sha256(SPEC.encode()).hexdigest(),
                results=rows, controller=exercise(root,compiler,runtime), new_model_calls=0, changes_to_rewards=0)


if __name__=='__main__':
    require(run(ROOT,['iverilog'],['vvp'])==read(ROOT/'ready-sites.json'),'Changed probe')
    print('Eight designs, three acceptance sites, 14 unforced pin sequences')
