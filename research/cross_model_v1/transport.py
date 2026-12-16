"""Direct hosted function calling. Only public messages reach the provider."""
from hashlib import sha256
import json
import os
import re
import time
from urllib.request import build_opener, HTTPRedirectHandler, Request

from environment.native_tools.run_v4 import Controller, prompt
from environment.artifact_task.session_v4 import save

MODELS = {'deepseek':'deepseek-flash', 'qwen':'qwen4-max'}
LIMITS = dict(actions=20, requests=20, tests=4, output_per_response=7000, solve_seconds=900)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                             separators=(',', ':')).encode()).hexdigest()


def tools(file):
    def function(name, description, **params):
        schema = dict(type='object', properties=params, required=list(params), additionalProperties=False)
        return dict(type='function', function=dict(name=name, description=description, parameters=schema))
    return [
        function('read', 'Read spec.md or the current editable artifact.',
                 file=dict(type='string', enum=['spec.md',file])),
        function('edit', 'Replace the named editable artifact with these exact complete contents. Only the fixed task filename is allowed.',
                 file=dict(type='string', enum=[file]), content=dict(type='string')),
        function('test', 'Run the public checker against the current artifact. Consumes one allowed public check.'),
        function('submit', 'Freeze the current artifact and stop solving. Independent final grading happens afterwards.')
    ]


def payload(provider, messages, file):
    reasoning = {'deepseek':dict(thinking=dict(type='disabled')), 'qwen':dict(enable_thinking=False)}
    return dict(model=MODELS[provider], messages=messages, tools=tools(file), stream=False,
                max_tokens=LIMITS['output_per_response'], **reasoning[provider])


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def endpoint(provider):
    if provider=='deepseek':
        return 'https://api.deepseek.com/chat/completions', os.environ['DEEPSEEK_API_KEY']
    require(provider=='qwen', 'Unknown profile')
    key = os.environ['DASHSCOPE_API_KEY']
    require(key.startswith('sk-') and not key.startswith('sk-sp-') and key==key.strip(), 'Batch API credential required')
    workspace = os.environ.get('DASHSCOPE_WORKSPACE_ID')
    if workspace is None and os.environ.get('DASHSCOPE_REGION')=='cn-beijing':
        return 'https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions', key
    require(workspace is not None, 'Set the mainland workspace or explicitly select cn-beijing')
    require(re.fullmatch('[a-zA-Z0-9-]{1,64}',workspace), 'Expected mainland workspace ID')
    return f'https://{workspace}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions', key


def post(provider, data, timeout):
    url,key = endpoint(provider)
    req = Request(url, json.dumps(data, allow_nan=False).encode(),
                  {'Content-Type':'application/json', 'Authorization':'Bearer '+key})
    with build_opener(NoRedirect).open(req, timeout=timeout) as response:
        return json.load(response)


def calls(response):
    choices = response['choices']
    require(len(choices)==1, 'Expected one completion')
    choice = choices[0]
    message = choice['message']
    require(message['role']=='assistant', 'Unexpected response role')
    if choice['finish_reason']!='tool_calls':
        require(not message.get('tool_calls'), 'Unfinished function list')
        return [],None
    batch = message['tool_calls']
    require(isinstance(batch,list) and batch, 'Empty function list')
    for call in batch:
        require(call['type']=='function' and isinstance(call['function']['arguments'],str)
                and isinstance(call['function']['name'],str), 'Malformed function envelope')
    # Disabled reasoning. Retain full responses privately, omit provider-only fields on replay.
    return batch,dict(role='assistant',content=message.get('content'),tool_calls=batch)


def solve(session, provider, exchange, *, clock=time.monotonic):
    """exchange receives the exact public request. Replay uses the same reduction."""
    c = Controller(session, LIMITS['requests'])
    history = [dict(role='user',content=prompt(session.filename,session.max_actions,session.max_tests))]
    deadline = clock()+LIMITS['solve_seconds']
    prior = []
    for step in range(1,LIMITS['requests']+1):
        remaining = deadline-clock()
        if remaining < 1:
            return 'time_limit'
        gate = c.dispatch(dict(kind='model_request',call_id=f'request-{step}',request_index=step,
                               prior_tool_results=prior))
        require(not gate['stop'], 'Denied request')
        response = exchange(step,payload(provider,history.copy(),session.filename),min(remaining,180))
        require(response.get('model') and response.get('id'), 'Missing server identity')
        c.response_received(dict(type='assistant/message',seq=step,
                                 data=dict(step=step,turn=1,usage=response.get('usage'))))
        batch,message = calls(response)
        if not batch:
            return response['choices'][0]['finish_reason']
        ids = [x['id'] for x in batch]
        require(all(isinstance(i,str) and 0<len(i)<=256 for i in ids) and len(ids)==len(set(ids))
                and not c.ids.intersection(ids),'Invalid call ID')
        history.append(message)
        for call in batch:
            if clock()>=deadline:
                return 'time_limit'
            f = call['function']
            reply = c.dispatch(dict(kind='tool_request',call_id=call['id'],name=f['name'],arguments=f['arguments']))
            obs = reply['observation']
            text = json.dumps(obs,ensure_ascii=False,separators=(',',':'))
            if f['name'] not in ('read','edit','test','submit'):
                text = 'Error: '+text
            if obs.get('status')=='ENV_ERROR':
                raise RuntimeError('Public grader unavailable')
            if reply['stop']:
                return 'submitted' if session.submitted else 'action_limit'
            history.append(dict(role='tool',tool_call_id=call['id'],content=text))
            c.returned(call['id'])
            prior.append(dict(call_id=call['id'],text_sha256=sha256(text.encode()).hexdigest()))
    return 'request_limit'


def metering(response):
    u = response['usage']
    counts = [u[k] for k in ('prompt_tokens','completion_tokens','total_tokens')]
    require(all(type(n) is int and n>=0 for n in counts) and sum(counts[:2])==counts[2] and counts[0]>0,
            'Unknown usage')
    return counts


def live(folder, provider, check):
    def send(index, body, timeout):
        check(body)
        receipt = folder/f'api-{index:02d}.json'
        require(not receipt.exists(),'Already requested')
        event = dict(request=body,started=time.time())
        save(receipt,event)
        response = post(provider,body,timeout)
        save(receipt,dict(event,response=response,ended=time.time()))
        metering(response)
        return response
    return send
