"""Reconstruct custom panel actions from operator receipts, without a model or a fresh grade."""
from pathlib import Path
from tempfile import TemporaryDirectory
from math import isfinite

from research.phase_iv import bench
from research.phase_iv6.coverage import digest, require
from . import suite
from .channels import v


def receipts(folder, seen, models):
    files = set(folder.glob('api-*.json'))
    require(files and len(files) % 2 == 0, 'Missing request or response')
    calls = []
    for step in range(1, len(files)//2 + 1):
        request = folder/f'api-{step:02d}.json'
        answer = request.with_suffix('.response.json')
        require({request, answer} <= files, 'Orphan or nonsequential response')
        first, last = v.read(request), v.read(answer)
        times = first['started'], last['ended']
        require(all(type(x) in (int, float) and isfinite(x) for x in times)
                and times[0] <= times[1], 'Invalid response interval')
        message = last['response']
        uid, model = message.get('id'), message.get('model')
        require(all(isinstance(x, str) and x.strip() for x in (uid, model)),
                'Missing response identity')
        require(uid not in seen, 'Repeated response within evaluation panel')
        seen.add(uid)
        models.add(model)
        require(len(models) == 1, 'Mixed returned models in evaluation panel')
        calls.append((first['request'], message))
    return calls


def inputs_for(folder, item):
    """Preserve the two historical materializers that key their input by condition."""
    base = folder/'input'
    slot = item['slot']
    if item['source'] == 'legacy' and item['profile'] in ('keep-study', 'join-study'):
        base = base/slot['condition']
    files = {key: base/key for key in ('spec.md', item['file'])}
    require(digest(files['spec.md']) == slot['spec'] and
            digest(files[item['file']]) == slot['initial'], 'Changed initial file')
    return files


def replay(folder, item, calls):
    """Use the same controller and its recorded clock. Never dispatch an external call."""
    slot = item['slot']
    require(slot['feedback'] == 'category', 'Different feedback policy')
    stop = v.read(folder/'stop.json')
    require(all(type(t) in (int, float) and isfinite(t) for t in stop['clock'])
            and sorted(stop['clock']) == stop['clock'], 'Invalid controller clock')
    times = iter(stop['clock'])
    used = []
    grades = set()
    session = folder/'session'
    name = item['file']
    task = dict(task_id=slot['task'], deliverable=name)
    inputs = inputs_for(folder, item)

    def send(step, body, timeout):
        require(step == len(used)+1 and step <= len(calls), 'Missing call')
        request, response = calls[step-1]
        require(v.api.digest(body) == v.api.digest(request), 'Public request changed')
        used.append(step)
        return response

    def bound(result, role, source):
        version = result.get('verifier')
        if isinstance(version, dict):
            version = v.api.digest(version)
        return (version == slot['verifier'] and result['evaluation_role'] == role
                and result['source_sha256'] == source and result['task_id'] == slot['task'])

    def grade(src, dest, role):
        receipt = session/dest.name/'result.json'
        # Preserve a real interrupted dispatch. Require the exact saved input,
        # no grade and an explicit last action ending in ENV_ERROR.
        if (role == 'public' and stop['reason'] == 'public_infrastructure'
                and dest.name == f"public-{stop['actions']:02d}" and not receipt.exists()
                and not stop['submitted'] and (receipt.parent/name).is_file()
                and digest(receipt.parent/name) == digest(src)):
            grades.add(dest.name)
            raise ValueError('Recorded public interruption')
        result = v.read(receipt)
        require(dest.name not in grades and bound(result, role, digest(src)),
                'Grade disagrees with replay')
        grades.add(dest.name)
        return result

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        s = v.start(root, task, inputs, grade, v.Limits(**slot['limits']))

        def clock():
            now = next(times, None)
            require(now is not None, 'Truncated controller clock')
            return now

        driver = suite.driver(item)
        if driver is bench:
            reason = bench.solve(s, slot, send, clock, {})
        else:
            driver.attach(s, slot)
            reason = v.solve(s, send, clock)
        require(next(times, None) is None and len(used) == len(calls)
                and reason == stop['reason'] and s.actions == stop['actions']
                and s.submitted is stop['submitted'] and s.tests == stop['tests'], 'Stop drift')
        raw = s.finalize(True)
        require(v.api.digest(raw) == v.api.digest(v.read(folder/'terminal.json')),
                'Terminal receipt mismatch')
        public = {x.name for x in session.glob('public-*')}
        require(public == grades - {'terminal'} and len(public) == s.tests, 'Missing test receipt')
        require(all((folder/p).exists() == s.submitted for p in
                    ('session/submission', 'session/terminal', 'reserved', 'reserved.json')),
                'Inconsistent submission evidence')
        if s.submitted:
            held = v.read(folder/'reserved.json')
            require(bound(held, 'heldout', raw['source_sha256'])
                    and held == v.read(folder/'reserved/result.json'), 'Held-out receipt drift')
        for path in root.rglob('*'):
            if path.is_file():
                original = folder/path.relative_to(root)
                require(original.is_file() and digest(original) == digest(path), 'Replay drift '+path.name)
        require({p.name for p in session.glob('candidate-*')} ==
                {p.name for p in s.out.glob('candidate-*')}, 'Extra edit evidence')
        return raw


def verdict(item, raw, row, boundaries, channels=False):
    """Check the direction and reason for an overlay. Fresh simulation is separate."""
    from . import revision, withdrawal, boundary_release as extra
    task = item['slot']['task']
    before = raw['reward']
    require(before is None or (type(before) is int and before in (0, 1)), 'Bad original reward')
    expected = dict(key=item['key'], submitted=row['submitted'], reward=before, category=raw['category'])
    if channels:
        from . import channel_change
        expected['assessment'] = channel_change.VERSION
    elif boundaries:
        expected['assessment'] = extra.gate.VERSION
    if row['submitted']:
        expected['source'] = raw['source_sha256']
        if task in revision.OBJECTS or task in withdrawal.OBJECTS:
            frame = task in withdrawal.OBJECTS
            expected.update(original_reward=before, method=withdrawal.VERSION if frame else revision.VERSION)
            if before == 1 and row['reward'] == 0 and 'boundary_check' not in row:
                expected.update(reward=0, category='frame_withdrawal_mismatch' if frame
                                else 'capture_priority_mismatch')
        if (boundaries or channels) and task in extra.gate.targets() and expected['reward'] == 1:
            check = row.get('boundary_check', {})
            require(check.get('status') in ('pass', 'counterexample') and
                    check.get('source') == expected['source'], 'Unbound supplementary grade')
            expected.update(prior_reward=1, method=extra.gate.VERSION, boundary_check=check)
            if check['status'] == 'counterexample':
                expected.update(reward=0, category=extra.LABEL)
        if channels and task in channel_change.targets() and expected['reward']==1:
            check = row.get('channel_check', {})
            require(check.get('status') in ('pass','counterexample') and
                    check.get('source')==expected['source'] and check.get('task')==task,
                    'Unbound channel review')
            expected.update(method=channel_change.VERSION,channel_check=check)
            if check['status']=='counterexample':
                expected.update(reward=0, category=channel_change.LABEL)
    require(v.api.digest(expected) == v.api.digest(row), 'Grade and revision disagree')
