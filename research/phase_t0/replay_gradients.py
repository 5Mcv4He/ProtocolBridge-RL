"""Post hoc audit of saved on-policy samples. No sampling, optimizer or model writes."""
import argparse
import json
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
from mlx.utils import tree_flatten, tree_map
from mlx_lm import load
from mlx_lm.tuner.trainer import grad_checkpoint
from mlx_lm.tuner.utils import linear_to_lora_layers
import numpy as np

from .audit import file_digest, load as rows
from .train import answer_loss


def read(path):
    return json.loads(path.read_text())


def flat(values):
    return np.concatenate([np.asarray(values[k], dtype=np.float64).ravel() for k in sorted(values)])


def audit(storage):
    run = storage / 'runs/formal15-online/model'
    base = storage / 'models/qwen-coder-15-q4'
    result = read(run / 'result.json')
    config = read(run / 'adapter_config.json')
    assert config['lora_parameters']['dropout'] == 0
    assert file_digest(base / 'model.safetensors') == 'abd54b2555041a24c99b2b10a9e09372ae8398d3edc871d571c34fb3363c705b'
    groups = list(rows(run / 'groups.jsonl'))
    policies = [run / f'policy-{i:02}.safetensors' for i in range(len(groups))]
    policies.append(run / 'adapters.safetensors')
    hashes = list(map(file_digest, policies))
    assert hashes[0] == result['warm_start_sha256'] == result['before_sha256']
    assert hashes[-1] == result['after_sha256']
    mx.set_memory_limit(int(3.5 * 1024**3))
    mx.set_cache_limit(128 * 1024**2)
    model, _ = load(str(base), tokenizer_config={'trust_remote_code': False})
    model.freeze()
    linear_to_lora_layers(model, config['num_layers'], config['lora_parameters'])
    grad_checkpoint(model.layers[0])
    derivative = nn.value_and_grad(model, lambda net, t, b, a: answer_loss(net, t, b) * a)
    first, second = 0., 0.
    report = []
    for i, group in enumerate(groups):
        assert i == group['group'] and group['policy_sha256'] == hashes[i]
        candidates = group['candidates']
        assert len(candidates) == 4
        for k, c in enumerate(candidates):
            receipt = read(run / f'rollout-{i:02}-{k:02}.json')
            assert all(c[key] == receipt[key] for key in
                       ('prompt_tokens', 'generated_tokens', 'behavior_token_logprobs',
                        'policy_sha256', 'reward', 'member'))
            assert c['policy_sha256'] == hashes[i]
        rewards = [c['reward'] for c in candidates]
        valid = [c for c in candidates if c['reward'] is not None]
        mean = sum(c['reward'] for c in valid) / len(valid) if valid else None
        assert group['baseline'] == mean
        changed = mean is not None and 0 < mean < 1
        assert changed == group['updated'] == (hashes[i] != hashes[i + 1])
        row = dict(group=i, rewards=rewards, before=hashes[i], after=hashes[i + 1],
                   updated=changed, original_gradient_norm=None)
        report.append(row)
        if not changed:
            continue
        model.load_weights(str(policies[i]), strict=False)
        model.train()
        old = mx.load(str(policies[i]))
        new = mx.load(str(policies[i + 1]))
        params = dict(tree_flatten(model.trainable_parameters()))
        assert old.keys() == new.keys() == params.keys()
        assert np.array_equal(flat(params), flat(old))
        total = None
        for c in valid:
            prompt = c['prompt_tokens']
            loss, g = derivative(model, prompt + c['generated_tokens'], len(prompt), c['reward'] - mean)
            mx.eval(loss, g)
            assert abs(loss.item() - c['recomputed_nll'] * (c['reward'] - mean)) < .01
            total = g if total is None else tree_map(lambda a, b: a + b, total, g)
        gradients = dict(tree_flatten(tree_map(lambda x: x / len(valid), total)))
        assert gradients.keys() == old.keys()
        grad = flat(gradients)
        delta = flat(new) - flat(old)
        assert np.isfinite(grad).all() and np.linalg.norm(grad) > 0
        # Compare recorded deltas with the analytical step vector in float64.
        # MLX 0.33 Adam defaults, no bias correction. Never apply it to weights.
        first = .9 * first + .1 * grad
        second = .999 * second + .001 * grad**2
        predicted = -result['lr'] * first / (np.sqrt(second) + 1e-8)
        row.update(replayed_gradient_l2=float(np.linalg.norm(grad)),
                   replayed_gradient_max_abs=float(np.abs(grad).max()),
                   changed_tensors=sum(not np.array_equal(np.asarray(old[k]), np.asarray(new[k])) for k in old),
                   delta_l2=float(np.linalg.norm(delta)), delta_max_abs=float(np.abs(delta).max()),
                   adam_relative_l2_residual=float(np.linalg.norm(delta - predicted) / np.linalg.norm(delta)))
        assert np.array_equal(flat(dict(tree_flatten(model.trainable_parameters()))), flat(old))
        mx.clear_cache()
    assert hashes == list(map(file_digest, policies))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('storage', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    evidence = audit(args.storage)
    with args.output.open('x') as stream:
        json.dump(evidence, stream, indent=2, allow_nan=False)
        stream.write('\n')
