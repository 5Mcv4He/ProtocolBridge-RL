"""Audit actual SDK executor feedback from deterministic zero-model exercises.

This mode does not create assistant messages or claim model feedback exposure.
It separately checks the raw registered calls, host dispatch, SDK-returned text
and post-submission execution boundary.
"""
import hashlib


def audit(events, calls, requests, planned, submitted):
    if requests or any(r.get('kind') in ('model_request', 'notification') for r in events):
        raise ValueError('Mechanism exercise must make no model requests')
    raw = [(x['id'], x['name'], x['arguments']) for x in planned]
    dispatched = [(r['request']['call_id'], r['request']['name'], r['raw_arguments']) for r in calls]
    if raw != dispatched or len({x[0] for x in raw}) != len(raw):
        raise ValueError('Planned and actual mechanism calls differ')
    reports = [r['result'] for r in events if r.get('kind') == 'mechanism_result']
    if len(reports) != 1 or not reports[0]['concluded']:
        raise ValueError('Missing completed SDK mechanism execution')
    received = []
    for row in reports[0]['results']:
        r = row['result']
        if r.get('isError'):
            raise ValueError('Unexpected SDK execution error')
        text = ''.join(c['text'] for c in r['content'] if c['type'] == 'text')
        received.append((row['callId'], hashlib.sha256(text.encode()).hexdigest()))
    if received != [(r['request']['call_id'], r['observation_text_sha256']) for r in calls]:
        raise ValueError('Actual SDK feedback differs from allowed observations')
    ended = False
    for row in calls:
        if ended and row['executed']:
            raise ValueError('Operation executed after submit')
        ended |= row['observation'].get('status') == 'SUBMITTED'
    if ended != submitted or any(r['model_receipt_confirmed'] for r in calls):
        raise ValueError('Incorrect submission or model exposure claim')
    return dict(schema='native-material-mechanism-audit-v1', accepted=True,
                registered_calls=len(raw), sdk_results=len(received),
                executed_operations=sum(r['executed'] for r in calls),
                model_inference_requests=0, observations_exposed_to_model=0, submitted=submitted)
