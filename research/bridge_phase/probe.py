"""Replay one fresh read on two reviewed, hash-pinned sources, never arbitrary RTL."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require
from research.cross_model_checkpoint import HOME, dump

PARENTS=HOME/'paired-study'
HERE=Path(__file__).resolve().parent
CANDIDATES={
    'deepseek':'a9e44499ad7e979c6610c50c74d82c4dafd3009d35fbe31222771589259a7351',
    'qwen':'b37178c6de13cb16f54cdac30050264d60b615b5997e01274488b6118cbeba6a',
}


def fingerprint(s):
    return sha256(s.encode()).hexdigest()


def material(provider):
    name=provider+'-001512a49acf7c78ea96-01'
    submitted=provider=='deepseek'
    row=read(PARENTS/('training' if submitted else 'interruptions')/(name+'.json'))
    source=row['submission'] if submitted else row['trace'][2]['action']['content']
    require(row['trial']==name and fingerprint(source)==CANDIDATES[provider]
            and (row['audit']['source'] if submitted else row['candidate'])==fingerprint(source),
            'Unexpected candidate bytes')
    return name,source


def simulation(source,compiler,runner):
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'bridge.sv').write_bytes(source.encode())
        subprocess.run([*compiler,'-g2012','-s','probe','-o','image','bridge.sv',HERE/'probe.sv'],
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,timeout=25,check=True)
        try:
            out=subprocess.run([*runner,'image'],timeout=4,capture_output=True,cwd=root,check=True)
            output=out.stdout
            status='finished'
        except subprocess.TimeoutExpired as exc:
            output=exc.stdout or b''
            status='time_limit'
        edges=[[int(v) for v in s.split()[1:]] for s in output.splitlines() if s.startswith(b'EDGE ')]
        require(edges and all(len(e)==7 for e in edges),'Missing edge observations')
        return dict(status=status,edges=edges)


def collect(compiler,runner):
    result={}
    for name in CANDIDATES:
        trial,source=material(name)
        if name=='deepseek':
            token="state        <= S_APB;\n              have_address <= 1'b1;"
            require(source.count(token)==1,'Ambiguous setup transition')
            modified=source.replace(token,token.replace("1'b1","1'b0"))
        else:
            start=source.index('IDLE: begin')
            end=source.index('SETUP: begin',start)
            # Only the in-window branch is exercised here.
            token="hreadyout = 1'b0;"
            require(source[start:end].count(token)==2,'Unexpected IDLE logic')
            modified=source[:start]+source[start:end].replace(token,"hreadyout = 1'b1;",1)+source[end:]
        runs=[simulation(s,compiler,runner) for s in [source,modified]]
        raw,local=runs
        require(local['status']=='finished' and len(local['edges'])==7
                and local['edges'][2][2:4]==[1,1]
                and [r[4:6] for r in local['edges'][3:]]==[[1,0],[1,1],[1,1],[0,0]],
                'Single-read diagnostic change failed')
        if name=='deepseek':
            require(raw['status']=='finished' and raw['edges'][3][4:6]==[1,1],
                    'Setup omission did not reproduce')
        else:
            require(raw['status']=='time_limit' and [r[0] for r in raw['edges']]==[5,15],
                    'No evidence of a stalled simulation at the address input')
        result[name]=dict(trial=trial,original_sha256=fingerprint(source),original=raw,
                          local_edit_sha256=fingerprint(modified),researcher_probe=local)
    return dict(schema='bridge-phase-probe-v1',source=sha(__file__),bench=sha(HERE/'probe.sv'),
                ordering=['time','rst_n','active','ready','select','enable','downstream_ready'],
                simulation_limit_seconds=4,new_model_calls=0,results=result)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),collect(['iverilog'],['vvp']))
