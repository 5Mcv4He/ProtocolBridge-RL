"""Frozen paired pass@1 using original independent functional HDL checkers."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import time
import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler
from .audit import digest, dump, load as rows
from .data import messages, grade,validate_input_split
from .train import answer_loss

def fragment(content):
    """Supplementary format-only extraction; strict results always use the raw reply."""
    clean=re.sub(r'/\*.*?\*/|//[^\n]*','',content,flags=re.S)
    found=re.findall(r'\bassign\s+([A-Za-z_]\w*)\s*=\s*([^;]+);',clean)
    return '\n'.join(f'assign {k} = {v};' for k,v in found)+'\n'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--adapter',type=Path)
    p.add_argument('--dataset',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--prefix',type=Path,required=True)
    p.add_argument('--stratum')
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    mx.set_memory_limit(int(3.5*1024**3));mx.set_cache_limit(128*1024**2)
    manifest=json.loads((a.dataset/'manifest.json').read_text())
    if manifest.get('version')=='t0-audio-repair-2-input-groups':
        validate_input_split(a.dataset)
    assert digest((a.dataset/'evaluation.jsonl').read_bytes())==manifest['files']['evaluation']
    conditions=manifest['evaluation']
    assert conditions['max_new_tokens']==512 and conditions['attempts']==1 and conditions['temperature']==0
    model,tokenizer=load(str(a.model),adapter_path=str(a.adapter)if a.adapter else None,
                         tokenizer_config={'trust_remote_code':False})
    if a.adapter and (a.adapter/'reload_probe.json').exists():
        probe=json.loads((a.adapter/'reload_probe.json').read_text())
        loss=float(answer_loss(model,probe['tokens'],probe['boundary']).item())
        assert abs(loss-probe['loss'])<1e-4,(loss,probe['loss'])
        dump(a.out/'reload-verification.json',dict(fresh_process=True,expected_loss=probe['loss'],
             actual_loss=loss,difference=abs(loss-probe['loss']),
             adapter_sha256=digest((a.adapter/'adapters.safetensors').read_bytes())))
    model.eval()
    results=[]
    with (a.out/'results.jsonl').open('x')as stream:
        for row in rows(a.dataset/'evaluation.jsonl'):
            if a.stratum and row['stratum']!=a.stratum:continue
            prompt=tokenizer.apply_chat_template(messages(row),tokenize=True,
                                                add_generation_prompt=True,return_dict=False)
            mx.reset_peak_memory()
            start=time.perf_counter()
            content='';ids=[];logps=[];last=None
            for last in stream_generate(model,tokenizer,prompt=prompt,max_tokens=512,
                                        sampler=make_sampler(temp=0),prefill_step_size=256):
                content+=last.text
                ids.append(int(last.token))
                logps.append(float(last.logprobs[last.token].item()))
            seconds=time.perf_counter()-start
            folder=a.out/f'{len(results):03}'
            folder.mkdir()
            (folder/'raw.txt').write_text(content)
            final=grade(row,content,a.prefix)
            heldout=grade(row,content,a.prefix,'heldout')
            initial=grade(row,row['initial'],a.prefix)
            normalized=grade(row,fragment(content),a.prefix)
            record=dict(trial=row['trial'],task=row['task'],family=row['family'],stratum=row['stratum'],
                        terminal=final,heldout=heldout,initial=initial,format_extracted=normalized,
                        output=content,output_sha256=digest(content),generation_ids=ids,
                        sampled_token_logprobs=logps,seconds=seconds,prompt_tokens=len(prompt),
                        generation_tokens=len(ids),inference_tokens_per_second=len(ids)/seconds,
                        generation_tps=last.generation_tps if last else None,
                        prompt_tps=last.prompt_tps if last else None,peak_mlx_bytes=mx.get_peak_memory(),
                        max_tokens_hit=len(ids)>=512)
            results.append(record);stream.write(json.dumps(record)+'\n');stream.flush()
            print(row['stratum'],row['trial'],final['reward'],final['category'],len(ids),flush=True)
            mx.clear_cache()
    assert len(results)==(8 if a.stratum else 32)
    groups=defaultdict(list)
    for r in results:groups[r['stratum']].append(r)
    groups['primary']=[r for r in results if r['stratum']!='memory']
    def summary(group):
        n=len(group)
        return dict(n=n,correct=sum(r['terminal']['reward']==1 for r in group),
                    valid_binary=sum(r['terminal']['reward']in (0,1)for r in group),
                    syntax_compile=sum(r['terminal']['category']!='invalid_submission'for r in group),
                    heldout_correct=sum(r['heldout']['reward']==1 for r in group),
                    format_extracted_correct=sum(r['format_extracted']['reward']==1 for r in group),
                    initial_wrong=sum(r['initial']['reward']==0 for r in group),
                    repaired=sum(r['initial']['reward']==0 and r['terminal']['reward']==1 for r in group),
                    regression=sum(r['initial']['reward']==1 and r['terminal']['reward']!=1 for r in group),
                    mean_output_tokens=sum(r['generation_tokens']for r in group)/max(1,n),
                    seconds=sum(r['seconds']for r in group))
    report=dict(model=str(a.model),adapter=str(a.adapter)if a.adapter else None,
                evaluation_sha256=manifest['files']['evaluation'],conditions=conditions,
                results_sha256=digest((a.out/'results.jsonl').read_bytes()),
                groups={k:summary(v)for k,v in groups.items()})
    dump(a.out/'summary.json',report);print(json.dumps(report),flush=True)

if __name__=='__main__':main()
