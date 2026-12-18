"""Bind independent request halves and response sampling to their accepting edges."""
from pathlib import Path

from research.phase_ii import aperture, half_reset
from research.phase_ii.audit import fingerprint, require
from task_families.router_v2.generate import verify

NOTE = """
## Handshake boundary

Only sample each request channel on its own VALID and READY handshake.
Unused inputs can change immediately after that edge. A new request may begin
on the cycle immediately after a response handshake. A reset between halves
cancels the accepted half, whichever was first. Only the completing APB
access determines the returned data and error.
"""


def contract(root):
    m = verify(root)
    task = m['task_id']
    require(m['family']=='x2p_three_target_router_v5' and task==m['parameters']['task_id'],
            'Different router family')
    source = (root/'tasks'/task/'spec.md').read_text()
    table = aperture.bounds(source)
    require(table==[(a,a+n-1) for a,n in m['parameters']['windows']], 'Different address map')
    if aperture.conflict(source):
        source = aperture.revise(source, m['parameters'])
    return source, table


def once(text, old, new):
    require(text.count(old)==1, 'Changed driver or fixture anchor')
    return text.replace(old, new)


def reverse(table):
    """Start with W before reset, then AW alone. Vary all unowned pins."""
    tb, vectors, count = aperture.material(table)
    halves = Path(__file__).with_suffix('.sv').read_text()
    halves = once(halves, 'BASE_ADDR', f"32'h{table[0][0]:08x}")
    mark = ' for(i=0;i<N;i=i+1) begin'
    tb = once(tb, mark, halves+mark)
    tb = once(tb, 's_arvalid ? addr : ~addr', "s_arvalid ? addr : (addr^32'h40000000)")
    tb = once(tb, 's_awvalid ? addr : ~addr', "s_awvalid ? addr : (addr^32'h10000000)")
    # Never use the DUT's choice of target to drive the oracle.
    tb = once(tb, 'pslverr=err ? lane : ~lane;',
              'pslverr=(err == (phase==2 && delay_left==0)) ? lane : ~lane;')
    tb = once(tb, 'prdata[32*j+:32]=read_value;',
              'prdata[32*j+:32]=(phase==2 && delay_left==0) ? read_value : ~read_value;')
    return tb, vectors, count


def challenges(table):
    return {'cancel_aw':half_reset.material(table), 'cancel_w':reverse(table)}


# Each change names the observation that must actually disagree.
MUTATIONS = {
    'late_data': ('pwdata<=data_buf;', 'pwdata<=s_wdata;', 'payload'),
    'late_lanes': ('pstrb<=strb_buf;', 'pstrb<=s_wstrb;', 'lanes'),
    'retain_w': ('target<=0; ah<=0; wh<=0;', "target<=0; ah<=0; wh<=(wh===1'b1 && !ah);", 'cancelled_w'),
    'setup_error': ('SETUP: state<=ACCESS;',
                    'SETUP: begin state<=ACCESS; s_bresp<=pslverr[target] ? 2 : 0; end',
                    'response'),
    'setup_read': ('SETUP: state<=ACCESS;',
                   'SETUP: begin state<=ACCESS; s_rdata<=prdata[32*target+:32]; end',
                   'read'),
    'wait_drift': ('ACCESS: if(pready[target]) begin',
                   'ACCESS: if(!pready[target]) paddr<=paddr+4; else begin', 'offset'),
}


def mutants(parent):
    for name,(old,new,check) in MUTATIONS.items():
        src = parent
        if name=='setup_error':
            src = once(src, "s_bresp<=pslverr[target] ? 2'b10 : 2'b00;", '')
        if name=='setup_read':
            src = once(src, 's_rdata<=prdata[32*target+:32];', '')
        src = once(src, old, new)
        aperture.check(src)
        yield name, src, check


def plans():
    """Derive public control identities from frozen trial material and the registry."""
    import json
    registry = Path('experiments/cross-model-v1/registry/entries.jsonl')
    entries = {r['task_id']:r for r in map(json.loads, registry.read_text().splitlines())
               if r['family']=='x2p_three_target_router_v5'}
    failures = {r['trial']:r for r in aperture.reconcile()['suspect']}
    result = {}
    for r,text,src in aperture.targets():
        key = r['task']
        if key not in entries:
            continue
        table = aperture.bounds(text)
        require(entries[key]['spec']==fingerprint(text), 'Spec drift')
        if aperture.conflict(text):
            text = aperture.revise(text, dict(task_id=key, purpose='Recompute inclusive subpage boundaries', windows=[[a,b-a+1] for a,b in table]))
        entry = result.setdefault(key, dict(package=entries[key]['package'], table=table,
                                            spec=fingerprint(text), revised=fingerprint(text+NOTE),
                                            history={}))
        if r['trial'] in failures:
            require(fingerprint(src)==failures[r['trial']]['source'], 'Changed failure')
            entry['history'][r['trial']] = fingerprint(src)
    require(set(result)==set(entries) and len(result)==5 and
            sum(len(p['history']) for p in result.values())==4, 'Missing parent cases')
    return result


def expected_cases(plan, mode):
    names = set(half_reset.LEGAL) | set(plan['history'])
    if mode=='cancel_aw':
        names.update(half_reset.FAULTS)
        if all(a%4096==0 for a,_ in plan['table']):
            names.remove('bad_base_mask')
    else:
        require(mode=='cancel_w', 'Wrong half')
        names.update(MUTATIONS)
    return names


def check_case(name, record, count, plan):
    if name in MUTATIONS or name in plan['history']:
        if name in MUTATIONS:
            require(record.get('check')==MUTATIONS[name][2], 'Wrong fault cause')
        else:
            require(record['source']==plan['history'][name], 'Wrong historical submission')
        require(record['status']=='counterexample' and 0<=record['index']<count
                and record['expected']!=record['actual'], 'Missing witness')
    else:
        half_reset.check_control(name, record, count)


def review(rows, mode):
    """Verify paired measurements. No inferred grade for an unobserved source."""
    import re
    cases = plans()
    keys = {(task,name) for task,p in cases.items() for name in expected_cases(p,mode)}
    require(len(rows)==len(keys) and {(r['task'],r['case']) for r in rows}==keys,
            'Missing or duplicate measurement')
    for task,plan in cases.items():
        bench,vectors,n = challenges(plan['table'])[mode]
        controls = (sorted(expected_cases(plan,mode)-plan['history'].keys())
                    if mode=='cancel_aw' else [*half_reset.LEGAL, *MUTATIONS])
        bank = set()
        for r in rows:
            if r['task']!=task:
                continue
            name = r['case']
            require(r['package']==plan['package'] and r['spec']==plan['spec']
                    and fingerprint(bench)==r['bench'] and fingerprint(vectors)==r['vectors']
                    and r['mode']==mode, 'Invalid task or schedule')
            for key in ('source','compile_sha256','run_sha256'):
                require(re.fullmatch('[0-9a-f]{64}',r[key]), 'Invalid digest')
            require(r['compile_exit']==r['run_exit']==0 and
                    min(r[k] for k in ('compile_s','simulation_s','compile_seconds','run_seconds'))>0,
                    'Nonfunctional evidence')
            if name in controls:
                require(r['selection']==controls.index(name) and re.fullmatch('[0-9a-f]{64}',r['bank']),
                        'Wrong selection')
                bank.add((r['bank'],r['compile_sha256'],r['compile_seconds']))
            else:
                require('bank' not in r and 'selection' not in r, 'Unexpected shared build')
            require(r['icarus']==r['vcs_result'], 'Inconsistent observations')
            check_case(name, dict(r['icarus'],source=r['source']), n, plan)
        require(len(bank)==1, 'Multiple control builds')
    return cases
