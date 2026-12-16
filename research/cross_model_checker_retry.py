"""One separately authorized fresh session after a rejection before the first reply."""
from pathlib import Path

from research import cross_model_rejoin as resumed
from research.cross_model_checker_retest import NAME, status, qualify, material, prior
from research.cross_model_v1 import bindings, campaign as c, episode, exchange
from research.cross_model_v1.episode import save, read, sha
from research.cross_model_v1.transport import MODELS, LIMITS, digest, require

TRIAL = resumed.hold.HOLD + '-retry-1'


def plan(home):
    root = home/NAME
    old = read(root/'plan.json')
    release = resumed.rejoin(home)
    require(read(home/'checker-rejoin.json') == release, 'Service not released')
    for slot in release['schedule']:
        require(status(root, slot, release['plan']) == 'sealed', 'Original batch still active')
    original, = [s for s in old['schedule'] if s['trial'] == resumed.hold.HOLD]
    rejected = resumed.hold.interruption(home)
    return dict(schema='checker-separate-retry-v1', parent=release['plan'],
                slot=dict(original, trial=TRIAL), interrupted=original['trial'],
                rejected_request=rejected['request'], service=sha(home/'checker-rejoin.json'),
                runner=sha(__file__), limits=old['limits'], policy=old['policy'],
                question='Can the same checker starter be repaired in a fresh session?',
                stop='One new start. Preserve original rejection. Keep all local and shared limits.')


def execute(home, monitor, originals):
    root = home/NAME
    policy = home/'paired-policy.json'
    cfg = read(policy)
    capacity = c.resource_check(monitor, cfg)
    with c.exclusive(home/'primary'), c.exclusive(root):
        spec = qualify(home, monitor, originals)
        require(spec == read(root/'plan.json') and cfg['mode'] == 'paired'
                and read(home/'primary/policy.json') == cfg and sha(policy) == spec['policy']
                and Path(cfg['root']).resolve() == (home/'primary').resolve()
                and sha(home/'bundle.json') == cfg['bindings'], 'Different campaign')
        receipt = home/'checker-retry.json'
        update = plan(home)
        if not receipt.exists():
            save(receipt, update)
        require(update == read(receipt), 'Retry plan changed')
        slot = update['slot']
        provider = slot['provider']
        c.endpoint(provider)
        budget = cfg['providers'][provider]
        folder = root/TRIAL
        require(not folder.exists(), 'Already started')
        record = spec['records'][slot['index']]
        task, files, grader = material(record)

        def guard(body, starting=False):
            require(update == read(receipt) == plan(home) and sha(policy) == spec['policy']
                    and cfg['source_files'] == c.code() and c.unchanged(cfg)
                    and all(sha(f) == spec['sources'][Path(f).name] for f in resumed.checker.TOOLS)
                    and sha(resumed.checker.old.OUTPUT) == spec['inventory'], 'Changed inputs')
            if not starting and not (folder/'api-01.json').exists():
                require(digest(body) == update['rejected_request'], 'Different initial request')
            local = resumed.checker_meter(home)
            total = prior.used(home, provider) + resumed.service(home, True) + local
            require(total['starts'] + int(starting) <= budget['max_starts'], 'Start limit')
            c.reserve(budget, total, body)
            c.reserve(dict(budget, max_micro_cny=spec['max_micro_cny_per_provider'],
                           reported_tokens_stop=spec['reported_tokens_stop_per_provider']), local, body)

        guard(dict(max_tokens=LIMITS['output_per_response']), True)
        capacity(dict(kind='finite', public_tests=task['public_tests']))
        folder.mkdir()
        save(folder/'slot.json', dict(slot=slot, scope=sha(receipt)))
        save(folder/'plan.json', dict(scope=sha(receipt), material=record))
        episode.run(folder, task, files, grader, provider, c.live(folder, provider, guard))
        result = episode.review(folder, task, files, grader, provider, bindings.Finite.replay)
        require(result['server_models'] == [MODELS[provider]] and (result['reward'] in (0, 1)
                or result['category'] in ('agent_incomplete', 'invalid_submission')), 'Needs review')
        save(folder/'result.json', result)
        row = exchange.project(folder, TRIAL, task, provider, result, starter=files[task['deliverable']])
        exchange.replay(row)
        save(folder/'projection.json', row)
        if result['submitted']:
            held = read(folder/'reserved.json')
            require(held['source_sha256'] == result['source'], 'Different evaluation file')
            save(folder/'evaluation.json', dict(trial=TRIAL, source=result['source'],
                 receipt=sha(folder/'reserved.json'), reward=held['reward'], category=held['category']))
        save(folder/'completion.json', dict(result_sha256=sha(folder/'result.json'),
                                           evidence_files=c.evidence_files(folder)))
        require(status(root, slot, sha(receipt)) == 'sealed', 'Unsealed retry')
        print(TRIAL, result['category'], result['reported_tokens'], flush=True)
