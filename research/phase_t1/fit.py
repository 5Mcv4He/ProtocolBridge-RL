"""Serial MLX training. Each process owns one model. Writes immutable checkpoints."""
import argparse
import json
import math
from pathlib import Path
import random
import time

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_unflatten, tree_map
from mlx_lm import load
from mlx_lm.tuner.trainer import grad_checkpoint
from mlx_lm.tuner.utils import linear_to_lora_layers
from mlx_lm.utils import get_total_parameters

from research.phase_t0.audit import load as rows, dump, file_digest
from research.phase_t0.train import answer_loss, verify_loss
from research.phase_t0.lengths import encode


def read(path):
    return json.loads(path.read_text())


def identity(size):
    ids = [x for x in read(Path('experiments/phase-t0/summary.json'))['models'] if x['precision']=='q4']
    return dict(zip(['05','15','3'],ids,strict=True))[size]


def system(text):
    return [{'role':'system','content':'Return the requested hardware assignment only. No prose or Markdown.'},
            {'role':'user','content':text}]


def encode_row(tokenizer, row, compatibility=False):
    if compatibility:
        return encode(tokenizer,row)
    args = dict(tokenize=True,return_dict=False)
    chat = system(row['prompt'])
    p = tokenizer.apply_chat_template(chat,add_generation_prompt=True,**args)
    t = tokenizer.apply_chat_template(chat+[{'role':'assistant','content':row['answer'].strip()}],
                                      add_generation_prompt=False,**args)
    assert t[:len(p)] == p and t[-2:] == [151645,198] and 151645 not in t[len(p):-2]
    # Match generation stop exactly. No supervision after the first im_end.
    return t[:-1],len(p)


def create(path, size, seed, adapter=None):
    mx.set_memory_limit(int(3.5*1024**3))
    mx.set_cache_limit(128*1024**2)
    mx.random.seed(seed)
    spec = identity(size)
    assert file_digest(path/'tokenizer.json') == spec['tokenizer_sha256']
    config = read(path/'config.json')
    assert config['quantization'] == dict(group_size=64, bits=4, mode='affine')
    assert (path/'model.safetensors').stat().st_size == spec['files']['model.safetensors']['bytes']
    net,tok = load(str(path),tokenizer_config={'trust_remote_code':False})
    assert net.model_type == 'qwen2' and 151645 in tok.eos_token_ids
    net.freeze()
    cfg = dict(num_layers=8, fine_tune_type='lora',
               lora_parameters=dict(rank=8, scale=16., dropout=0., keys=['self_attn.q_proj','self_attn.v_proj']))
    linear_to_lora_layers(net,8,cfg['lora_parameters'])
    if adapter:
        assert read(adapter/'adapter_config.json') == cfg
        net.load_weights(str(adapter/'adapters.safetensors'),strict=False)
    grad_checkpoint(net.layers[0])
    trainable = dict(tree_flatten(net.trainable_parameters()))
    assert len(trainable)==32 and all(k.endswith(('.lora_a','.lora_b')) for k in trainable)
    mx.eval(trainable)
    return net,tok,cfg


def norm(tree):
    return mx.sqrt(sum(mx.sum(v.astype(mx.float32)**2) for _,v in tree_flatten(tree)))


def update(net, opt, grad, clip=None):
    before = net.trainable_parameters()
    magnitude = norm(grad).item()
    assert math.isfinite(magnitude)
    factor = min(1., clip/max(magnitude,1e-12)) if clip else 1.
    if factor < 1:
        grad = tree_map(lambda v: v*factor,grad)
    clipped = norm(grad).item() if factor < 1 else magnitude
    opt.update(net,grad)
    after = net.trainable_parameters()
    mx.eval(after,opt.state)
    diff = tree_map(lambda x,y:x-y,after,before)
    delta = norm(diff).item()
    assert math.isfinite(delta)
    return dict(grad_l2=magnitude,clipped_l2=clipped,delta_l2=delta,step=int(opt.step.item()))


def checkpoint(path, net, opt, cfg, state):
    path.mkdir()
    dump(path/'adapter_config.json',cfg)
    hashes = {}
    for name,tree in [('adapters',net.trainable_parameters()),('optimizer',opt.state)]:
        dest = path/(name+'.safetensors')
        mx.save_safetensors(str(dest),dict(tree_flatten(tree)))
        hashes[name]=file_digest(dest)
    dump(path/'state.json',dict(state,**hashes))


def order_for(count, seed, epochs, order):
    rng = random.Random(seed)
    indices = []
    for _ in range(epochs):
        seq = list(range(count))
        if order == 'shuffle':
            rng.shuffle(seq)
        elif order != 'fixed':
            raise ValueError(order)
        indices.extend(seq)
    return indices


def fit(a):
    train, valid = list(rows(a.train)), list(rows(a.valid))
    order = order_for(len(train),a.order_seed,a.epochs,a.order)
    assert len(order)%a.accum==0
    limit = len(order)//a.accum
    if a.stop:
        assert 0 < a.stop <= limit
        limit = a.stop
    a.out.mkdir(parents=True,exist_ok=False)
    assert file_digest(a.model/'model.safetensors')==identity(a.size)['files']['model.safetensors']['sha256']
    net,tok,cfg = create(a.model,a.size,a.seed,a.resume or a.warm)
    samples = [encode_row(tok,r,a.t0) for r in train]
    validation = [encode_row(tok,r,a.t0) for r in valid]
    assert all(0 < b < len(t) <= 1024 for t,b in samples+validation)
    if a.t0:
        probe = verify_loss(net,*samples[0])
    else:
        from .loss_audit import compare
        probe = compare(net,*samples[0])
        # Identical hidden states, different GEMM shapes. Test the mask separately
        # from BF16 output projection drift (unit roundoff 2**-8).
        assert probe['relative_head_l2'] < 2**-8, probe
        assert probe['ce_residual'] < 1e-5, probe
        assert probe['next_shift_error']>0.1, probe
        mx.clear_cache()
    params = dict(tree_flatten(net.trainable_parameters()))
    config = dict(model=identity(a.size), parameters=get_total_parameters(net),
                  trainable=sum(x.size for x in params.values()), lora=cfg, seed=a.seed,
                  order_seed=a.order_seed,order=a.order,epochs=a.epochs,lr=a.lr,accum=a.accum,
                  batch=1,checkpointing=True,max_length=1024,t0=a.t0,
                  types=sorted({str(v.dtype) for v in params.values()}),
                  training=file_digest(a.train),validation=file_digest(a.valid),
                  source=file_digest(Path(__file__)),loss_source=file_digest(Path('research/phase_t0/train.py')),
                  supervised_stop=[151645,198] if a.t0 else [151645])
    dump(a.out/'config.json',config)
    dump(a.out/'loss_check.json',probe)
    dump(a.out/'order.json',order)
    opt = optim.Adam(learning_rate=a.lr)
    if a.resume:
        state = read(a.resume/'state.json')
        for item in ('optimizer','adapters'):
            assert file_digest(a.resume/(item+'.safetensors')) == state[item]
        previous=read(a.resume.parent/'config.json')
        if previous['source']!=config['source']:
            # R2 spans a diagnostics-only revision. Only the reviewed file pair may resume.
            from .compatibility import verified_pair
            assert verified_pair(previous['source'],config['source'])
            dump(a.out/'resume_sources.json',dict(previous=previous['source'],current=config['source']))
            previous=dict(previous,source=config['source'])
        assert previous == config
        assert read(a.resume.parent/'order.json') == order
        opt.state = tree_unflatten(list(mx.load(str(a.resume/'optimizer.safetensors')).items()))
        assert int(opt.step.item()) == state['step']
    offset=int(opt.step.item())
    assert offset < limit
    def evaluate():
        net.eval()
        value = sum(answer_loss(net,*s).item() for s in validation)/len(validation)
        net.train()
        assert math.isfinite(value)
        return value
    def save(n):
        value=evaluate()
        checkpoint(a.out/f'step-{n:04}',net,opt,cfg,dict(step=n,valid=value))
        print('checkpoint',n,value,flush=True)
    save(offset)
    if a.resume:
        assert read(a.out/f'step-{offset:04}/state.json') == state
    net.train()
    gradfn = nn.value_and_grad(net,answer_loss)
    start=time.perf_counter()
    tokens=answers=effective=0
    with (a.out/'steps.jsonl').open('x') as log:
        for i in range(offset,limit):
            tic=time.perf_counter()
            grad=None
            losses=[]
            total=labels=0
            for j in order[i*a.accum:(i+1)*a.accum]:
                t,b = samples[j]
                loss,g = gradfn(net,t,b)
                mx.eval(loss,g)
                assert math.isfinite(loss.item())
                losses.append(loss.item())
                grad = g if grad is None else tree_map(lambda x,y:x+y,grad,g)
                total+=len(t)
                labels+=len(t)-b
            grad=tree_map(lambda v:v/a.accum,grad)
            stats=update(net,opt,grad)
            assert stats['step']==i+1
            effective+=stats['delta_l2']>0
            tokens+=total
            answers+=labels
            row=dict(stats,loss=sum(losses)/len(losses),tokens=total,answers=labels,
                     seconds=time.perf_counter()-tic,peak=mx.get_peak_memory())
            log.write(json.dumps(row)+'\n')
            log.flush()
            if (i+1)%a.interval==0 or i+1==limit:
                save(i+1)
            mx.clear_cache()
    wall=time.perf_counter()-start
    result=dict(offset=offset,steps=limit-offset,nonzero=effective,seconds=wall,
                tokens=tokens,answers=answers,peak=mx.get_peak_memory())
    dump(a.out/'result.json',result)
    print(result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('model','train','valid','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--size',choices=['05','15','3'],required=True)
    p.add_argument('--seed',type=int,default=21)
    p.add_argument('--order-seed',type=int,default=21)
    p.add_argument('--order',choices=['shuffle','fixed'],default='shuffle')
    p.add_argument('--epochs',type=int,default=2)
    p.add_argument('--accum',type=int,default=2)
    p.add_argument('--lr',type=float,default=2e-4)
    p.add_argument('--interval',type=int,default=38)
    p.add_argument('--t0',action='store_true')
    p.add_argument('--stop',type=int)
    source=p.add_mutually_exclusive_group()
    source.add_argument('--resume',type=Path)
    source.add_argument('--warm',type=Path)
    fit(p.parse_args())
