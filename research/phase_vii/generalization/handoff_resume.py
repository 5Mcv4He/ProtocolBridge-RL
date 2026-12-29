"""Continue only a completed fit's interrupted deterministic evaluation in a fresh directory."""
from pathlib import Path
import json
import shutil
import sys
import time

from research.phase_vi.assets import require
from research.phase_vi.pipeline import read
from research.phase_vii.archive import digest


def prefix(path, tests, width):
    records = []
    for line in (path / 'outputs.ndjson').read_bytes().splitlines():
        r = json.loads(line)
        require(r['id'] == tests[len(records)]['id'] and len(r['ids']) == r['tokens'],
                'Partial answer mismatch')
        records.append(r)
    require(0 < len(records) < len(tests) and len(records) % width == 0, 'Incomplete batch boundary')
    return records


def finish(out, plan, prior, signature):
    from research.phase_vii.generalization import module_fit, sft
    start = time.monotonic()
    cfg = read(plan)
    full = 'short_tokens' in cfg
    engine, width = (module_fit, 4) if full else (sft, 8)
    root = plan.parent
    require(prior.name == out.name == plan.stem and digest(plan) == signature and
            digest(Path(engine.__file__)) == cfg['code'], 'Run identity')
    guard = read(prior / 'guard.json')
    require(bool(guard['guard_stop']) and guard['exit_code'] != 0 and
            not (prior / 'result.json').exists(), 'Already finished')
    for name, expected in cfg['files'].items():
        require(digest(root / name) == expected, 'Inputs changed')
    train = read(root / cfg['train']).get(cfg['arm'], [])
    test = read(root / cfg['test'])['test']
    records = prefix(prior, test, width)
    model = Path('.local/t0/storage/models/qwen-coder-' + cfg['size'] + '-q4')
    weights = engine.identity(cfg['size'])['files']['model.safetensors']['sha256']
    require(engine.sha(model / 'model.safetensors') == weights, 'Base weights changed')
    adapter = None
    if train:
        steps = [json.loads(r) for r in (prior/'steps.ndjson').read_text().splitlines()]
        require(len(steps) == len(train) and all(i == x['step'] and x['delta_l2'] > 0
                for i, x in enumerate(steps, 1)), 'Unfinished fit')
        adapter = prior / 'final'
        require(read(adapter/'state.json')['step'] == len(train), 'Checkpoint step')
        require(read(adapter/'state.json')['adapters'] == digest(adapter/'adapters.safetensors'),
                'Checkpoint digest')
        shutil.copytree(adapter, out/'final')
        shutil.copyfile(prior/'steps.ndjson', out/'steps.ndjson')
    elif 'start' in cfg:
        adapter = root / cfg['start'] / 'final'
        require(digest(adapter / 'adapters.safetensors') == cfg['adapter'], 'Different adapter')
    net, tok, _ = engine.create(model, cfg['size'], cfg['seed'], adapter)
    engine.mx.set_cache_limit(48*1024**2)
    net.eval()
    encoded = [engine.encode_row(tok, x) for x in train]
    prompts = [tok.apply_chat_template(engine.system(t['prompt']), tokenize=True, return_dict=False,
                                       add_generation_prompt=True) for t in test]
    rows = []
    with (out/'outputs.ndjson').open('x') as stream:
        for k in range(0, len(test), width):
            if k < len(records):
                generated = [(r['ids'], r['stop']) for r in records[k:k+width]]
            else:
                generated, _ = engine.run_batch(net, tok, prompts[k:k+width], cfg['max_tokens'])
            for ids, stop in generated:
                if stop == 'stop':
                    require(ids[-1] in tok.eos_token_ids, 'Missing EOS')
                text = tok.decode(ids[:-1] if stop == 'stop' else ids)
                row = dict(id=test[len(rows)]['id'], tokens=len(ids), stop=stop, text=text)
                if k < len(records):
                    require(dict(row, ids=ids) == records[len(rows)], 'Prior answer changed')
                rows.append(row)
                print(json.dumps(dict(row, ids=ids)), file=stream, flush=True)
    require(len(rows) == len(test), 'Short run')
    result = dict(plan=cfg, weights=weights, prompt=sum(map(len, prompts)),
                  fit_prompt=sum(j for x, j in encoded), labels=sum(len(x)-j for x, j in encoded),
                  steps=len(train), generated=sum(r['tokens'] for r in rows), rows=rows,
                  seconds=time.monotonic()-start, peak=engine.mx.get_peak_memory(),
                  resume=dict(code=digest(Path(__file__)), reused=len(records),
                              prior=digest(prior/'outputs.ndjson')))
    if train:
        result['adapter'] = digest(adapter/'adapters.safetensors')
    with (out/'result.json').open('x') as f:
        json.dump(result, f, allow_nan=False)


if __name__ == '__main__':
    finish(*map(Path, sys.argv[1:4]), sys.argv[4])
