"""Reconstruct revision and feedback timelines from the sealed primary campaign."""
from hashlib import sha256

from research.cross_model_v1.transport import LIMITS, MODELS, digest, metering, prompt, require, tools


def fingerprint(text):
    return sha256(text.encode()).hexdigest()


def timeline(data, entry):
    """A request can propose several actions before observing any of their results."""
    task = data['task']
    cap = task.get('public_tests', LIMITS['tests'])
    initial = data['initial']
    current = entry['initial']
    require(task['task_id'] == entry['task_id'] and task['deliverable'] == entry['file']
            and fingerprint(initial[entry['file']]) == current
            and fingerprint(initial['spec.md']) == entry['spec']
            and cap == entry['public_tests'], 'Material or budget mismatch')
    limits = dict(LIMITS, tests=cap)
    require(digest([prompt(entry['file'], limits['actions'], cap), tools(entry['file']), limits])
            == entry['public_protocol'], 'Prompt, tools or budget drift')
    if 'audit' in data:
        require(data['limits'] == limits, 'Unexpected session limits')
    calls, receipts = [], []
    tokens = 0
    for index, message in enumerate(data['requests'], 1):
        response = message['response']
        require(response['model'] == MODELS[data['provider']], 'Unexpected provider alias')
        tokens += metering(response)[2]
        receipts.append(response['id'])
        for call in response['choices'][0]['message'].get('tool_calls') or ():
            calls.append((index, call['function']['name'], tokens))
    trace = data['trace']
    require(len(calls) == len(trace) <= limits['actions']
            and len(receipts) <= limits['requests'], 'Check unexecuted tail or quota')
    events = []
    tests = 0
    for i, ((request, tool, spend), event) in enumerate(zip(calls, trace), 1):
        obs = event['observation']
        delivered = event['observation_delivered']
        require(i == event['action_index'] and delivered == (request < len(receipts)),
                'Feedback boundary drift')
        step = dict(action=i, request=request, tool=tool, tokens=spend, delivered=delivered)
        if not event['executed']:
            require(obs['status'] == 'REJECTED', 'Silent rejection')
            step['reason'] = obs['reason']
            if obs['reason'] == 'test_budget_exhausted':
                require(tool == 'test' and tests == cap, 'Early test rejection')
        else:
            require(tool == event['action']['tool'], 'Wrong dispatch')
            if tool == 'edit':
                current = fingerprint(event['action']['content'])
            elif tool == 'test':
                tests += 1
                grade = data['public'][f'public-{i:02d}']
                reward = grade['reward']
                require(not isinstance(reward, bool) and grade['source_sha256'] == current
                        and reward == {'PASS': 1, 'FAIL': 0, 'INVALID': None,
                                       'ENV_ERROR': None}[obs['status']]
                        and obs['remaining_test_calls'] == cap-tests >= 0, 'Unbound public test')
                step['status'] = obs['status']
            elif tool == 'submit':
                require(i == len(trace) and data['audit']['submitted']
                        and fingerprint(data['submission']) == current
                        == data['terminal']['source_sha256'], 'Wrong freeze')
            else:
                require(tool == 'read', 'Unknown action')
            if tool != 'read':
                require(obs['source_sha256'] == current, 'Version mismatch')
        events.append(dict(step, version=current, left=cap-tests))
    require(tests == len(data['public']), 'Orphan test')
    return events, receipts, tokens, limits


def behavior(events, initial, submitted, reward):
    tests = [e for e in events if 'status' in e]
    edits = [e for e in events if e['tool'] == 'edit' and 'reason' not in e]
    seen = {initial}
    current = initial
    changes = []
    for e in edits:
        if e['version'] != current:
            changes.append(e)
        current = e['version']
        seen.add(current)
    final = current if submitted else None
    matched = [t for t in tests if t['version'] == final]
    passes = [t for t in tests if t['status'] == 'PASS']
    fails = [t for t in tests if t['status'] == 'FAIL']
    last = tests[-1] if tests else None
    changed = changes[-1] if changes else None
    untested = submitted and not matched
    # For a causal opportunity the FAIL must precede the edit request, and the
    # PASS must reach a later request before freezing the same file.
    retest = next((p for p in passes if changed and p['delivered']
                   and p['action'] > changed['action'] and p['version'] == final), None)
    chain = bool(reward == 1 and retest and any(
        f['delivered'] and f['request'] < changed['request'] and f['version'] != final
        for f in fails))
    exhaustion = next((t for t in tests if not t['left']), None)
    if matched and reward is not None:
        for t in matched:
            if t['status'] in ('PASS','FAIL'):
                require((t['status'] == 'PASS') == (reward == 1), 'Investigate same-byte disagreement')
    return dict(
        first=tests[0]['status'] if tests else 'NONE',
        last=last['status'] if last else 'NONE',
        first_pass_tokens=passes[0]['tokens'] if passes else None,
        first_pass_action=passes[0]['action'] if passes else None,
        first_failure_tokens=fails[0]['tokens'] if fails else None,
        tests=len(tests), edits=len(edits), no_change=len(edits)-len(changes),
        returns=len(changes)+1-len(seen),
        rejected=sum('reason' in e for e in events),
        denied_tests=sum(e.get('reason') == 'test_budget_exhausted' for e in events),
        after_cap_edits=sum(not e['left'] for e in edits),
        after_cap_changes=sum(not e['left'] for e in changes),
        exhausted=bool(exhaustion),
        exhaustion_seen_before_change=bool(exhaustion and changed and exhaustion['delivered']
                                           and exhaustion['request'] < changed['request']),
        last_change_action=changed['action'] if changed else None,
        last_test_action=last['action'] if last else None,
        cap_action=exhaustion['action'] if exhaustion else None,
        last_pass_changed=bool(submitted and passes and final != passes[-1]['version']),
        tested_after_change=bool(matched and (not changed or matched[-1]['action'] > changed['action'])),
        submitted_untested=untested,
        public_binary=any(t['status'] in ('PASS','FAIL') for t in matched),
        post_fail_retest=any(f['delivered'] and f['request'] < e['request']
                             and e['version'] != f['version'] and e['action'] < t['action']
                             and e['version'] == t['version'] and t['status'] in ('PASS','FAIL')
                             for f in fails for e in changes for t in tests),
        regression_observed=any(p['action'] < f['action'] for p in passes for f in fails),
        repair_opportunity_chain=chain,
        prior_pass_restored=bool(chain and any(p['version'] == final and p['action'] < changed['action']
                                                for p in passes)),
        final_matches_public_failure=any(t['status'] == 'FAIL' for t in matched),
        same_request_edit_submit=bool(submitted and changed and changed['request'] == events[-1]['request']))


def audit(data, entry, result):
    events, receipts, tokens, limits = timeline(data, entry)
    submitted = result['submitted']
    require(submitted == any(e['tool'] == 'submit' and 'reason' not in e for e in events),
            'Missing submission event')
    outcome = data.get('terminal', data)
    require(not isinstance(outcome['reward'], bool) and result['reward'] == outcome['reward']
            and result['category'] == outcome['category'], 'Different final outcome')
    b = behavior(events, entry['initial'], submitted, result['reward'])
    if result['reviewed']:
        for k in ('tests', 'edits', 'submitted_untested', 'rejected'):
            require(result[k] == b[k], 'Summary drift ' + k)
        require(tokens == result['reported_tokens'] and len(events) == result['actions']
                and len(receipts) == result['requests'], 'Resource drift')
    else:
        require(tokens == result['usage']['tokens'], 'Partial usage drift')
    meta = {k: entry[k] for k in ('base','family','kind','domain','goal','file','initial',
                                   'spec','start','gate','runtime','public_protocol')}
    identity = {k: result[k] for k in ('trial','provider','task','condition','repeat','reviewed',
                                      'submitted','category','reward')}
    return dict(**identity, **meta, **b, tokens=tokens, limits=limits, events=events,
                source=result.get('source'), feedback=data.get('feedback'), seal=data.get('seal'),
                plan=data['plan'], model=MODELS[data['provider']], qualification=entry.get('qualification'),
                verifier=entry.get('verifier',entry.get('verification')), profile=entry['kind'],
                revision=entry.get('revision'), package=entry.get('package'),
                stop=result.get('stop', 'interrupted'), responses=len(receipts),
                actions_left=limits['actions']-len(events),
                requests_left=limits['requests']-len(receipts) if result['reviewed'] else None,
                cost=result.get('cost'), seconds=data.get('seconds')), receipts
