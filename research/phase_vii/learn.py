"""Offline action readout. Run as script from the frozen T2.5 checkout (MLX)."""
from pathlib import Path
import hashlib
import json
import random
import sys
import time

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from research.phase_t1.fit import create, identity, checkpoint, update
from research.phase_t2.agent import action_ids, logp, pick, pack


def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def tokens(tok, text):
    return tok.apply_chat_template([dict(role='system', content='Select one permitted action letter.'),
        dict(role='user', content=text)], tokenize=True, return_dict=False, add_generation_prompt=True)


def run(path, data, config):
    start = time.monotonic()
    assert sha(data) == config['sha'] and sha(Path(__file__)) == config['trainer']
    size, seed, arm = [config[k] for k in ('size', 'seed', 'arm')]
    model = Path('.local/t0/storage/models/qwen-coder-'+size+'-q4')
    weights = identity(size)['files']['model.safetensors']['sha256']
    assert sha(model/'model.safetensors') == weights
    net, tok, cfg = create(model, size, seed)
    mx.set_cache_limit(48*1024**2)
    labels = action_ids(tok, 'AB')
    corpus = json.loads(data.read_text())
    def encode(rows):
        return [(tokens(tok, row['text']), row['truth']) for row in rows]
    test = {k: encode(v) for k, v in corpus['test'].items() if k in config['eval']}
    train = [] if arm == 'base' else encode(corpus['train'][arm])
    seen = {tuple(x) for x, _ in train}
    assert all(tuple(x) not in seen for batch in test.values() for x, _ in batch)
    result = dict(config=config, weights=weights, ids=labels, trained=0, context=0,
                  unique=len(seen), scores={}, evaluation_tokens=0)
    if train:
        assert len(train) % 4 == 0
        opt = optim.Adam(learning_rate=config['lr'])
        def objective(net, batch, actions):
            return -pick(logp(net, batch), actions).mean()
        fn = nn.value_and_grad(net, objective)
        net.train()
        rng = random.Random(seed)
        with (path/'steps.ndjson').open('x') as log:
            for epoch in range(config['epochs']):
                order = list(range(len(train)//4))
                rng.shuffle(order)
                for i in order:
                    x, y = zip(*train[i*4:i*4+4])
                    loss, grad = fn(net, pack(x, labels), list(y))
                    stats = update(net, opt, grad, 1.)
                    assert stats['delta_l2'] > 0
                    result['trained'] += len(x)
                    result['context'] += sum(map(len, x))
                    print(json.dumps(dict(epoch=epoch, slot=i, loss=loss.item(), **stats)), file=log, flush=True)
        checkpoint(path/'final', net, opt, cfg, dict(step=opt.step.item()))
        result['adapter'] = sha(path/'final/adapters.safetensors')
    result['setup_and_fit'] = time.monotonic()-start
    net.eval()
    for key, rows in test.items():
        vals = []
        for i in range(0, len(rows), 4):
            ps = [x for x, _ in rows[i:i+4]]
            vals += logp(net, pack(ps, labels)).tolist()
            result['evaluation_tokens'] += sum(map(len, ps))
        pred = [int(a < b) for a, b in vals]
        hit = [p == y for p, (_, y) in zip(pred, rows, strict=True)]
        result['scores'][key] = dict(n=len(hit), hits=sum(hit),
            paired=sum(all(hit[i:i+2]) for i in range(0,len(hit),2)),
            robust=sum(all(hit[i:i+4]) for i in range(0,len(hit),4)),
            prediction=pred, logp=vals)
        print(key, sum(hit), len(hit), result['scores'][key]['robust'], flush=True)
    result.update(seconds=time.monotonic()-start, peak=mx.get_peak_memory())
    with (path/'result.json').open('x') as f:
        json.dump(result, f, allow_nan=False)


if __name__ == '__main__':
    run(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text()))
