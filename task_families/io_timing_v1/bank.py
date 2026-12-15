"""Prove application of every I/O constraint by a within-run differential observation."""
import math
from hashlib import sha256
from pathlib import Path
import re
import time

from environment.ahb_admission_v1 import write_new
from environment.ahb_banked_admission_v1 import archive_check
from .jobs import ShortJob, MODULE, bundle, parse, require, sha, read

GOAL = 'io_delay_contract'
PATHS = {'a':('a','y_reg/D'), 'b':('b','z_reg/D'), 'y':('y_reg/CP','y'), 'z':('z_reg/CP','z')}
# Independent endpoint requirements in ps. Do not take the target from the submitted SDC.
TARGET = {'a':[110,410],'b':[220,520],'y':[-120,320],'z':[-230,430]}
VERSION = 'O-2018.06-SP1'


def audit(dc,pt,net,raw,role):
    for text in (dc,pt):
        require(re.findall(r'^\s*Version (\S+) for linux64',text,re.M)==[VERSION], 'Tool version')
        require(not re.search(r'^\s*(Fatal|FATAL|Error-)',text,re.M),'Incomplete flow')
    require(not re.search(r'^\s*(Error|Warning):',dc,re.M)
            and re.findall(r'^PB_(\w+)=(\d+)$',dc,re.M)==[(x,'0' if x=='LATCHES' else '1')
                    for x in ('ANALYZE','LINK','DESIGN','COMPILE','LATCHES','DC_DONE')],'Incomplete DC run')
    # Restrict this teaching-library exception to two specific diagnostics.
    expected = ['Error: Library '+n+' does not have a complete set of trip-point thresholds. (DBR-207)'
                for n in ('class','ports')]
    require([line.strip() for line in pt.splitlines() if line.lstrip().startswith('Error:')]==expected
            and all(line.endswith('(CLE-100)') for line in pt.splitlines() if line.lstrip().startswith('Warning:')),
            'Changed tool diagnostics')
    structure = re.sub(r'\s+','',re.sub(r'//.*','',net))
    require(structure=='modulebridge(clk,a,b,y,z);inputclk,a,b;outputy,z;'
            'FD1y_reg(.D(a),.CP(clk),.Q(y));FD1z_reg(.D(b),.CP(clk),.Q(z));endmodule',
            'Unexpected transformation')
    events = [s.split() for s in pt.splitlines() if s.startswith('PB_')]
    period = dict(public=10,terminal=8,heldout=12)[role]
    require(len(events)==19 and events[:2]==[['PB_CLOCK',f'{period:.6f}'],['PB_FLOPS','2']]
            and events[-1]==['PB_DONE'],'Unfinished timing run')
    base = {}
    delta = {name:[] for name in PATHS}
    limits = parse(raw)
    ordered = [(phase,k,sense) for phase in ('zero','delivered') for k in PATHS for sense in ('min','max')]
    for words,(phase,k,sense) in zip(events[2:-1],ordered):
        require(words[:-1]==['PB_PATH',phase,k,sense,*PATHS[k]], 'Missing or redirected path')
        value = float(words[-1])*1000
        require(math.isfinite(value) and abs(value)<50000,'Unconstrained path')
        if phase=='zero':
            base[k,sense] = value
        else:
            shift = (value-base[k,sense])*(1 if sense=='min' else -1)
            require(abs(shift-limits[k][int(sense=='max')])<=0.2,'Constraint not applied')
            delta[k].append(round(shift))
    passed = delta==TARGET
    return dict(checks=8,period_ns=period,applied_ps=delta,verification_complete=True,
                category='pass' if passed else 'transaction_mismatch',reward=int(passed),
                diagnostics=['DBR-207']*2,version=VERSION)


class Grader:
    goal = GOAL

    def __init__(self,config):
        self.config = config
        self.digest = sha(config)
        self.transport = ShortJob(config)

    def measure(self,path,role,h,launch):
        raw = (path/'candidate.json').read_bytes()
        require(role in ('public','terminal','heldout') and sha256(raw).hexdigest()==h
                and sha(self.config)==self.digest,'Changed candidate or configuration')
        record = dict(schema='io-constraint-v1',goal=GOAL,source_sha256=h,evaluation_role=role)
        try:
            parse(raw)
        except ValueError:
            require(not (path/'deployment.json').exists(),'Invalid file launched')
            return dict(record,verification_complete=False,reward=None,category='invalid_submission')
        files = bundle(raw,role,self.config)
        identity = dict(role=role,source=h,config=self.digest,grader=sha(__file__))
        if launch:
            self.transport.launch(files,MODULE,[],path,identity)
            self.transport.collect(path,[*files,'grade'],identity,320)
        root = path/'evidence'
        request = read(root/'request.json')
        require(archive_check(path)=={str(f.relative_to(root)) for f in root.rglob('*') if f.is_file()}
                and read(path/'job.json')['exit_code']==0 and request==read(path/'deployment.json')['request']
                and request['module']==MODULE and request['args']==[] and request['identity']==identity
                and request['files']=={k:sha256(v).hexdigest() for k,v in files.items()}
                and all((root/n).read_bytes()==v for n,v in files.items()),'Unverified run')
        folder = root/'grade'
        stats = read(folder/'timing.json')
        require(stats['dc']['exit']==stats['pt']['exit']==0 and stats['mapped']==sha(folder/'mapped.v')
                and all(0<stats[k]['seconds']<130 for k in ('dc','pt')),'Tool failure')
        verdict = audit(*[(folder/n).read_text() for n in ('dc.log','pt.log','mapped.v')],raw,role)
        return dict(record,**verdict,archive=sha(path/'evidence.tgz'),mapped=stats['mapped'],
                    compile_seconds=stats['dc']['seconds'],pt_seconds=stats['pt']['seconds'])

    def grade(self,source,out,role):
        start = time.monotonic()
        path = Path(out)
        path.mkdir(parents=True)
        (path/'candidate.json').write_bytes(Path(source).read_bytes())
        result = self.measure(path,role,sha(source),True)
        require(sha(source)==result['source_sha256'],'Changed delivery')
        result['wall_seconds'] = time.monotonic()-start
        write_new(path/'result.json',result)
        return result


def replay(grader,path,role,digest):
    result = read(path/'result.json')
    require(result['wall_seconds']>=0 and result==dict(grader.measure(path,role,digest,False),
            wall_seconds=result['wall_seconds']),'Changed constraints verdict')
    return result
