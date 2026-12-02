"""Fresh, bounded grading of one candidate, without control-bank dispatch.

The caller supplies a trusted frozen role input. A candidate can neither choose
that input nor change the runner. Functional verdicts require real activity;
compile and infrastructure failures remain distinct.
"""
import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from .contract import validate
from .grade_inputs import validate_input, vector_text
from .grade_tb import render
from .grade_results import compile_result, simulation_result

HERE = Path(__file__).parent
SOURCES = ('__init__.py', 'contract.py', 'generate.py', 'bridge.sv.in', 'tb.sv.in',
           'grade_inputs.py', 'grade_tb.py', 'grade_results.py', 'grade.py')
SCENARIOS = ((0, 0), (1, 0), (2, 0), (3, 0), (0, 1))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_policy(text):
    clean = lambda s: re.sub(r'/\*.*?\*/|//[^\n]*', ' ', s, flags=re.S)
    s = clean(text)
    if not s.strip() or len(text.encode()) > 24000:
        return 'empty_or_oversized'
    if any(c in s for c in ('"', '`', '\\', '#', '$')) or '::' in s:
        return 'external_or_simulation_construct'
    if re.search(r'\b(initial|final|bind|force|release|import|export|program|class|interface|package|assume|assert|cover)\b', s):
        return 'unsupported_construct'
    if re.findall(r'\bmodule\s+(\w+)', s) != ['bridge'] or len(re.findall(r'\bendmodule\b', s)) != 1:
        return 'module_contract'
    if re.search(r'\.\s*[A-Za-z_]', s):
        return 'hierarchy_or_instance'
    header = re.match(r'\s*(module\s+bridge\s*\(.*?\)\s*;)', s, re.S)
    expected = clean((HERE/'bridge.sv.in').read_text().split(' localparam logic')[0])
    normalize = lambda t: re.sub(r'\b(logic|wire|reg)\b|\s+', '', t)
    return None if header and normalize(header[1]) == normalize(expected) else 'fixed_interface'


def grade(contract, source, value, config, out):
    validate(contract);validate_input(contract, value)
    source, out = Path(source).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    data = source.read_bytes()
    (out/'candidate.sv').write_bytes(data)
    result = dict(schema='ahb-independent-grade-v1', task_id=contract['task_id'],
                  evaluation_role=value['role'], reward=None, category='infrastructure_error',
                  verification_complete=False, source_sha256=sha(out/'candidate.sv'),
                  sources={name: sha(HERE/name) for name in SOURCES}, runs=[])
    def save():
        result['wall_seconds'] = time.monotonic()-started
        tmp=out/'result.tmp';tmp.write_text(json.dumps(result, indent=2)+'\n');tmp.replace(out/'result.json')
    def check():
        if any(sha(HERE/name) != h for name,h in result['sources'].items()) or sha(out/'candidate.sv') != result['source_sha256'] or sha(source) != result['source_sha256']:
            raise ValueError('Candidate or grader changed during execution')
    try:
        try:text=data.decode('utf-8')
        except UnicodeDecodeError:
            result.update(category='invalid_submission', reason='invalid_encoding');return result
        bad = source_policy(text)
        if bad:
            result.update(category='invalid_submission', reason=bad);return result
        if set(config) != {'eda_env_script', 'ahb', 'apb'}:
            raise ValueError('Exact trusted deployment fields required')
        for name in config:Path(config[name]).resolve(strict=True)
        if shutil.disk_usage(out).free < 4*1024**3:
            raise RuntimeError('Free space below 4 GiB')
        (out/'contract.json').write_text(json.dumps(contract, indent=2)+'\n')
        (out/'input.json').write_text(json.dumps(value, indent=2)+'\n')
        (out/'config.json').write_text(json.dumps(config, indent=2)+'\n')
        (out/'vectors.txt').write_text(vector_text(value))
        (out/'tb.sv').write_text(render(len(value['vectors'])))
        binding = {name: sha(out/name) for name in ('candidate.sv', 'contract.json', 'input.json', 'vectors.txt', 'tb.sv', 'config.json')}
        binding['environment_entry'] = sha(config['eda_env_script'])
        result['inputs'] = binding
        build=out/'build';build.mkdir()
        def execute(label, args, limit):
            check()
            if any(sha(out/name) != h for name,h in binding.items() if name != 'environment_entry') or sha(config['eda_env_script']) != binding['environment_entry']:
                raise ValueError('Execution inputs changed')
            command='source '+shlex.quote(config['eda_env_script'])+' || exit 125; ulimit -v 4194304; ulimit -f 131072; exec '
            command+=' '.join(shlex.quote(str(a)) for a in ['timeout', '-k', '10', str(limit)]+args)
            begin=time.monotonic()
            with (out/(label+'.log')).open('wb') as log:
                try:
                    p=subprocess.run(['/bin/bash','-lc',command],cwd=str(build),stdout=log,stderr=subprocess.STDOUT,timeout=limit+20)
                    rc=p.returncode
                except subprocess.TimeoutExpired:rc=124
            return dict(exit_code=rc,wall_seconds=time.monotonic()-begin,log_sha256=sha(out/(label+'.log'))), (out/(label+'.log')).read_text(errors='replace')
        args=['vcs','-full64','-sverilog','-ntb_opts','uvm','-timescale=1ns/1ps','+define+UVM_DISABLE_AUTO_ITEM_RECORDING','+define+UVM_PACKER_MAX_BYTES=1500000','+define+SVT_APB_MAX_DATA_WIDTH=32','+define+SVT_APB_MAX_ADDR_WIDTH=32','+define+SVT_APB_MAX_NUM_SLAVES_1']
        for role in ('ahb','apb'):
            for folder in ('include/sverilog','src/sverilog/vcs'):args.append('+incdir+'+str(Path(config[role])/folder))
        args += [str(out/'candidate.sv'),str(out/'tb.sv'),'-top','tb','-o','simv']
        save();comp,log=execute('compile',args,600);result['compile']=comp;save()
        if comp['exit_code']:
            result.update(compile_result(log,comp['exit_code']));return result
        result['binary_sha256']=sha(build/'simv')
        for phase,pipeline in SCENARIOS:
            if sha(build/'simv') != result['binary_sha256']:raise ValueError('Compiled candidate identity changed')
            label='sim-reset-%d-pipeline-%d'%(phase,pipeline)
            execution,log=execute(label,[str(build/'simv'),'+UVM_VERBOSITY=UVM_LOW','+UVM_MAX_QUIT_COUNT=1','+vectors='+str(out/'vectors.txt'),'+reset_phase=%d'%phase,'+pipeline=%d'%pipeline],120)
            verdict=simulation_result(log,execution['exit_code'],value,phase,pipeline)
            result['runs'].append(dict(label=label,reset_phase=phase,pipeline=pipeline,execution=execution,verdict=verdict));save()
            if verdict['reward'] != 1:
                result.update({k:verdict[k] for k in ('reward','category','verification_complete')});return result
        result.update(reward=1.0,category='pass',verification_complete=True)
        return result
    except (ValueError, RuntimeError, OSError) as e:
        result.update(reward=None,category='infrastructure_error',verification_complete=False,exception_type=type(e).__name__)
        return result
    finally:
        try:check()
        except (ValueError,OSError):result.update(reward=None,category='source_changed',verification_complete=False)
        save()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('contract','source','input','config','out'):p.add_argument('--'+name,required=True)
    a=p.parse_args()
    read=lambda p:json.loads(Path(p).read_text())
    result=grade(read(a.contract),a.source,read(a.input),read(a.config),a.out)
    print(json.dumps(result,indent=2))
    # Semantic outcomes are recorded independently of process exit status.
    return 0 if result['category'] in ('pass','compile_error','transaction_functional_error','protocol_timing_error','invalid_submission') else 2
if __name__=='__main__':raise SystemExit(main())
