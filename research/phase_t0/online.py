"""Tiny on-policy, verifiable-reward group-relative REINFORCE experiment (not GRPO)."""
import argparse
import json
from pathlib import Path
import time
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten,tree_map
from mlx_lm import load,stream_generate
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tuner.utils import linear_to_lora_layers
from mlx_lm.tuner.trainer import grad_checkpoint
from .audit import load as rows,dump,file_digest
from .data import messages,grade
from .lengths import encode
from .train import answer_loss

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--adapter',type=Path,required=True)
    p.add_argument('--train',type=Path,required=True)
    p.add_argument('--prefix',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--groups',type=int,default=8)
    p.add_argument('--seed',type=int,default=41)
    p.add_argument('--lr',type=float,default=1e-5)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    mx.set_memory_limit(int(3.5*1024**3));mx.set_cache_limit(128*1024**2)
    mx.random.seed(a.seed)
    config=json.loads((a.adapter/'adapter_config.json').read_text())
    model,tokenizer=load(str(a.model),tokenizer_config={'trust_remote_code':False})
    model.freeze()
    linear_to_lora_layers(model,config['num_layers'],config['lora_parameters'])
    model.load_weights(str(a.adapter/'adapters.safetensors'),strict=False)
    grad_checkpoint(model.layers[0])
    initial={k:mx.array(v)for k,v in tree_flatten(model.trainable_parameters())}
    mx.eval(initial)
    mx.save_safetensors(str(a.out/'initial.safetensors'),initial)
    dump(a.out/'adapter_config.json',config)
    pool=list(rows(a.train))
    # Choose one real training start per represented contract, never evaluation rows.
    selected=[]
    for r in pool:
        if r['task']not in {x['task']for x in selected}: selected.append(r)
    optimizer=optim.Adam(learning_rate=a.lr)
    weighted_gradient=nn.value_and_grad(model,lambda m,t,b,adv:answer_loss(m,t,b)*adv)
    start=time.perf_counter();updates=0;rollouts=0;binary=0;null=0
    with (a.out/'groups.jsonl').open('x')as journal:
        for group in range(a.groups):
            sample=selected[group%len(selected)]
            prompt=tokenizer.apply_chat_template(messages(sample),tokenize=True,
                                                add_generation_prompt=True,return_dict=False)
            model.eval()
            policy=a.out/f'policy-{group:02}.safetensors'
            mx.save_safetensors(str(policy),dict(tree_flatten(model.trainable_parameters())))
            identity=file_digest(policy)
            candidates=[]
            for member in range(4):
                tokens=[];lp=[];content=''
                tic=time.perf_counter()
                for response in stream_generate(model,tokenizer,prompt=prompt,max_tokens=160,
                                                sampler=make_sampler(temp=1.0),prefill_step_size=256):
                    tokens.append(int(response.token));lp.append(float(response.logprobs[response.token].item()))
                    content+=response.text
                judged=grade(sample,content,a.prefix)
                reward=judged['reward']
                null+=reward is None;binary+=reward in (0,1);rollouts+=1
                # Preserve the actual sample/reward even if probability checking
                # or the subsequent backward pass fails.
                dump(a.out/f'rollout-{group:02}-{member:02}.json',dict(
                    group=group,member=member,trial=sample['trial'],policy_sha256=identity,
                    output=content,prompt_tokens=prompt,generated_tokens=tokens,
                    behavior_token_logprobs=lp,reward=reward,category=judged['category']))
                sequence=prompt+tokens
                recomputed=float(answer_loss(model,sequence,len(prompt)).item())
                observed=-sum(lp)/len(lp)
                assert abs(recomputed-observed)<.08,(recomputed,observed,'policy probability mismatch')
                candidates.append(dict(member=member,policy_sha256=identity,output=content,
                     prompt_tokens=prompt,generated_tokens=tokens,behavior_token_logprobs=lp,
                     reward=reward,category=judged['category'],seconds=time.perf_counter()-tic,
                     recomputed_nll=recomputed,observed_nll=observed))
                mx.clear_cache()
            valid=[c for c in candidates if c['reward']in (0,1)]
            baseline=sum(c['reward']for c in valid)/len(valid)if valid else None
            gradients=None;used=0
            model.train()
            if baseline is not None and 0<baseline<1:
                for candidate in valid:
                    advantage=candidate['reward']-baseline
                    loss,g=weighted_gradient(model,prompt+candidate['generated_tokens'],len(prompt),advantage)
                    mx.eval(loss,g)
                    gradients=g if gradients is None else tree_map(lambda x,y:x+y,gradients,g)
                    used+=1
                optimizer.update(model,tree_map(lambda x:x/used,gradients))
                mx.eval(model.trainable_parameters(),optimizer.state)
                updates+=1
                mx.save_safetensors(str(a.out/'adapters.safetensors'),dict(tree_flatten(model.trainable_parameters())))
            record=dict(group=group,trial=sample['trial'],task=sample['task'],policy_sha256=identity,
                        candidates=candidates,baseline=baseline,updated=bool(used),valid=len(valid))
            journal.write(json.dumps(record)+'\n');journal.flush()
            print('group',group,'rewards',[c['reward']for c in candidates],'update',bool(used),flush=True)
            mx.clear_cache()
    model.eval()
    trained=dict(tree_flatten(model.trainable_parameters()))
    mx.save_safetensors(str(a.out/'adapters.safetensors'),trained)
    probe=encode(tokenizer,pool[0])
    dump(a.out/'reload_probe.json',dict(tokens=probe[0],boundary=probe[1],loss=float(answer_loss(model,*probe).item())))
    changes={k:float(mx.max(mx.abs(trained[k]-initial[k])).item())for k in initial}
    result=dict(method='on-policy group-relative REINFORCE, token-mean objective; no clipping, no KL, not GRPO',
                groups=a.groups,group_size=4,temperature=1,seed=a.seed,lr=a.lr,
                generated_by_current_policy=True,historical_trajectories_used_as_rollouts=False,
                train_sha256=file_digest(a.train),warm_start_sha256=file_digest(a.adapter/'adapters.safetensors'),
                rollouts=rollouts,binary=binary,null_excluded=null,updates=updates,
                updated_tensors=sum(v>0 for v in changes.values()),changes=changes,
                before_sha256=file_digest(a.out/'initial.safetensors'),
                after_sha256=file_digest(a.out/'adapters.safetensors'),
                seconds=time.perf_counter()-start,peak_mlx_bytes=mx.get_peak_memory(),
                limitations=['single-step repair only, no tool rollout','invalid/null rewards excluded, not converted to zero',
                             'group mean includes own reward; exploratory biased group baseline',
                             'eight or fewer source contracts, no broad RL generalization claim'])
    dump(a.out/'result.json',result);print(json.dumps(result),flush=True)
    if not updates or not result['updated_tensors']:
        print('No nonzero policy update; do not claim a completed RL loop.',flush=True)
        raise SystemExit(2)

if __name__=='__main__':main()
