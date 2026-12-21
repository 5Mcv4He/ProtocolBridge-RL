"""Single-device LoRA/MLX affine 4-bit QLoRA with complete answer-only supervision."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
import time
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map, tree_unflatten
from mlx_lm import load
from mlx_lm.tuner.trainer import grad_checkpoint
from mlx_lm.tuner.utils import linear_to_lora_layers
from mlx_lm.utils import get_total_parameters
from .audit import dump, digest, load as read_rows
from .lengths import encode
from .data import validate_input_split

def answer_loss(model, tokens, boundary):
    # Qwen2-specific output-head slicing: mathematically identical to masking the
    # full logits, but avoids allocating prompt_length * vocabulary logits.
    inputs=mx.array([tokens[:-1]])
    hidden=model.model(inputs)[:,boundary-1:,:]
    logits=(model.model.embed_tokens.as_linear(hidden) if model.args.tie_word_embeddings
            else model.lm_head(hidden))
    return nn.losses.cross_entropy(logits,mx.array([tokens[boundary:]])).mean()

def verify_loss(model,tokens,boundary):
    a=answer_loss(model,tokens,boundary)
    logits=model(mx.array([tokens[:-1]]))[:,boundary-1:,:]
    b=nn.losses.cross_entropy(logits,mx.array([tokens[boundary:]])).mean()
    mx.eval(a,b)
    assert abs(a.item()-b.item())<1e-4,(a.item(),b.item())
    return dict(sliced=a.item(),full_masked=b.item(),difference=abs(a.item()-b.item()))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--data',type=Path)
    p.add_argument('--valid',type=Path)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--steps',type=int,default=100)
    p.add_argument('--layers',type=int,default=4)
    p.add_argument('--rank',type=int,default=8)
    p.add_argument('--lr',type=float,default=2e-4)
    p.add_argument('--accumulate',type=int,default=1)
    p.add_argument('--max-length',type=int,default=2048)
    p.add_argument('--seed',type=int,default=21)
    p.add_argument('--checkpoint',action='store_true')
    p.add_argument('--probe-length',type=int)
    p.add_argument('--probe-target-length',type=int,default=128)
    p.add_argument('--memory-gib',type=float,default=3.5)
    p.add_argument('--resume',type=Path,help='Restore adapter and Adam state into a NEW output directory')
    a=p.parse_args()
    if a.data and (a.data.parent/'manifest.json').exists():
        manifest=json.loads((a.data.parent/'manifest.json').read_text())
        if manifest.get('version')=='t0-audio-repair-2-input-groups':
            validate_input_split(a.data.parent)
            if a.data.name=='consistent-targets.jsonl':
                plan=json.loads((a.data.parent/'consistent-target-plan.json').read_text())
                assert digest(a.data.read_bytes())==plan['derived_sha256']
                assert plan['source_sha256']==manifest['files']['train']
    a.out.mkdir(parents=True,exist_ok=False)
    mx.set_memory_limit(int(a.memory_gib*1024**3));mx.set_cache_limit(128*1024**2)
    mx.random.seed(a.seed)
    model,tokenizer=load(str(a.model),tokenizer_config={'trust_remote_code':False})
    assert model.model_type=='qwen2','Loss slicing is qualified only for Qwen2 architecture'
    total=get_total_parameters(model)
    model.freeze()
    config=dict(num_layers=a.layers,fine_tune_type='lora',
                lora_parameters=dict(rank=a.rank,scale=16.,dropout=0.,keys=['self_attn.q_proj','self_attn.v_proj']))
    linear_to_lora_layers(model,a.layers,config['lora_parameters'])
    if a.resume:
        assert json.loads((a.resume/'adapter_config.json').read_text())==config
        model.load_weights(str(a.resume/'adapters.safetensors'),strict=False)
    if a.checkpoint: grad_checkpoint(model.layers[0])
    flat=dict(tree_flatten(model.trainable_parameters()))
    initial={k:mx.array(v)for k,v in flat.items()}
    mx.eval(initial)
    mx.save_safetensors(str(a.out/'initial.safetensors'),initial)
    dump(a.out/'adapter_config.json',config)
    if a.probe_length:
        # Synthetic compute boundary only: not a semantically shortened engineering example.
        tokens=tokenizer.encode('module a; wire valid; endmodule\n')
        tokens=(tokens*(a.probe_length//len(tokens)+1))[:a.probe_length]
        assert 0<a.probe_target_length<len(tokens)
        samples=[(tokens,len(tokens)-a.probe_target_length)]
    else:
        assert a.data
        samples=[encode(tokenizer,r)for r in read_rows(a.data)]
        assert all(len(t)<=a.max_length for t,b in samples),'Reject overlength; never truncate code'
    validation=[encode(tokenizer,r)for r in read_rows(a.valid)]if a.valid else samples[:min(8,len(samples))]
    assert all(0<b<len(t) for t,b in samples+validation)
    loss_test=verify_loss(model,*(samples[0] if len(samples[0][0])<=1024 else
                                 (samples[0][0][-512:],384)))
    trainable=sum(v.size for v in flat.values())
    spec={k:str(v)if isinstance(v,Path)else v for k,v in vars(a).items()}
    spec.update(total_parameters=total,trainable_parameters=trainable,batch_size=1,
                training_code_sha256=digest(Path(__file__).read_bytes()),
                data_sha256=digest(a.data.read_bytes())if a.data else None,
                valid_sha256=digest(a.valid.read_bytes())if a.valid else None,
                weight_bytes=sum(f.stat().st_size for f in a.model.glob('*.safetensors')),
                loss='answer_only_causal_cross_entropy',loss_equivalence=loss_test,
                prompt_tokens=sum(b for t,b in samples),target_tokens=sum(len(t)-b for t,b in samples))
    dump(a.out/'run_config.json',spec)
    def validation_loss():
        model.eval()
        values=[float(answer_loss(model,*s).item()) for s in validation]
        model.train()
        return sum(values)/len(values)
    initial_loss=validation_loss()
    mx.reset_peak_memory()
    value_grad=nn.value_and_grad(model,answer_loss)
    optimizer=optim.Adam(learning_rate=a.lr)
    if a.resume:
        optimizer.state=tree_unflatten(list(mx.load(str(a.resume/'optimizer.safetensors')).items()))
        previous=json.loads((a.resume/'run_config.json').read_text())
        assert all(previous[k]==spec[k]for k in ('seed','lr','accumulate','data_sha256','valid_sha256'))
    offset=int(optimizer.step.item())
    rng=random.Random(a.seed)
    order=[]
    while len(order)<(offset+a.steps)*a.accumulate:
        batch=list(range(len(samples)));rng.shuffle(batch);order.extend(batch)
    records=[]
    start=time.perf_counter()
    stop='complete'
    try:
        with (a.out/'steps.jsonl').open('x')as log:
            for step in range(a.steps):
                begin=time.perf_counter()
                gradients=None;losses=[];n_input=n_target=0
                for micro in range(a.accumulate):
                    tokens,boundary=samples[order[(offset+step)*a.accumulate+micro]]
                    loss,grads=value_grad(model,tokens,boundary)
                    mx.eval(loss,grads)
                    losses.append(loss.item())
                    gradients=grads if gradients is None else tree_map(lambda x,y:x+y,gradients,grads)
                    n_input+=len(tokens);n_target+=len(tokens)-boundary
                gradients=tree_map(lambda x:x/a.accumulate,gradients)
                optimizer.update(model,gradients)
                mx.eval(model.trainable_parameters(),optimizer.state)
                seconds=time.perf_counter()-begin
                row=dict(step=step+1,optimizer_step=offset+step+1,loss=sum(losses)/len(losses),seconds=seconds,
                         processed_tokens=n_input,target_tokens=n_target,
                         tokens_per_second=n_input/seconds,target_tokens_per_second=n_target/seconds,
                         peak_mlx_bytes=mx.get_peak_memory(),active_mlx_bytes=mx.get_active_memory())
                log.write(json.dumps(row)+'\n');log.flush();records.append(row)
                print(json.dumps(row),flush=True)
                if (step+1)%25==0:
                    mx.save_safetensors(str(a.out/'adapters.safetensors'),dict(tree_flatten(model.trainable_parameters())))
                mx.clear_cache()
    except KeyboardInterrupt:
        stop='interrupted_checkpoint_saved'
    trained=dict(tree_flatten(model.trainable_parameters()))
    mx.save_safetensors(str(a.out/'adapters.safetensors'),trained)
    mx.save_safetensors(str(a.out/'optimizer.safetensors'),dict(tree_flatten(optimizer.state)))
    changed={k:float(mx.max(mx.abs(trained[k]-initial[k])).item())for k in initial}
    final_loss=validation_loss()
    reload_probe=dict(tokens=samples[0][0],boundary=samples[0][1],
                      loss=float(answer_loss(model,*samples[0]).item()))
    dump(a.out/'reload_probe.json',reload_probe)
    result=dict(stop=stop,steps=len(records),optimizer_step_before=offset,
                optimizer_step_after=int(optimizer.step.item()),seconds=time.perf_counter()-start,
                initial_validation_loss=initial_loss,final_validation_loss=final_loss,
                peak_mlx_bytes=mx.get_peak_memory(),parameter_max_abs_changes=changed,
                updated_tensors=sum(v>0 for v in changed.values()),
                initial_sha256=digest((a.out/'initial.safetensors').read_bytes()),
                trained_sha256=digest((a.out/'adapters.safetensors').read_bytes()),
                mean_tokens_per_second=sum(r['processed_tokens']for r in records)/max(1e-9,sum(r['seconds']for r in records)),
                mean_step_seconds=sum(r['seconds']for r in records)/max(1,len(records)))
    dump(a.out/'result.json',result)
    print(json.dumps(result),flush=True)
    assert records and result['updated_tensors']>0,'No verified optimizer update'
    if stop!='complete': raise SystemExit(130)

if __name__=='__main__':main()
