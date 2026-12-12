"""Prepare a repair episode from an admitted base task and witnessed starter.

Historical task consumption and grading remain unchanged. No API call occurs
during preparation. Model execution additionally requires repair qualification.
"""
import argparse
import json
from pathlib import Path
from environment.task_consumer_v5 import prepare as base_prepare
from environment.history_repair_view_v1 import bind
from environment.native_tools import run_history_repair_v1 as runner
from environment.frozen_eda_job_v1 import sha


def prepare(index, task_id, input_plan, starter, qualification, out, trial_id,
            model='deepseek-flash', max_output_tokens=4096):
    # The base producer checks the actual runnable pool and role inputs. Its
    # output is kept separate from the new versioned repair plan.
    out = Path(out)
    if out.exists() or out.with_suffix('.base.json').exists():
        raise ValueError('Never overwrite an existing prepared episode')
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        plan = base_prepare(index, task_id, input_plan, Path(temp)/'base.json',
                            trial_id, model, max_output_tokens)
    if plan['domain'] != 'ahb_to_apb_v1':
        raise ValueError('Unsupported repair domain')
    row = plan['trials'][0]
    row['repair'] = bind(starter, row['admission'], plan['config'])
    if qualification is not None:
        from environment.history_repair_qualification_v1 import validate
        validate(qualification, plan['config'], plan['domain'])
        plan.update(repair_qualification=str(Path(qualification).resolve()),
                    repair_qualification_sha256=sha(qualification))
    else:
        # A preparation without qualification is usable only for explicitly
        # scripted zero-model acceptance; no automatic capability downgrade.
        plan['mode'] = 'mechanism'
    plan.update(schema='native-history-repair-study-v1',
                runner='environment.native_tools.run_history_repair_v1',
                repair_producer_sha256=sha(__file__),
                source_files={n:sha(runner.ROOT/n) for n in sorted(runner.required_sources(plan['domain']))})
    with out.open('x') as f:
        json.dump(plan, f, indent=2); f.write('\n')
    return plan


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('index', 'task_id', 'input_plan', 'starter', 'qualification', 'out', 'trial_id'):
        p.add_argument(name)
    args = vars(p.parse_args())
    result = prepare(**args)
    print(json.dumps(dict(mode=result['mode'], repair_id=result['trials'][0]['repair']['repair_id'])))
