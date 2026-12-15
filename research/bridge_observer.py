"""Replay cycle samples. Attribute only observed obligations, never the watchdog."""
from collections import Counter
from scripts.legacy_score_v1 import require

ORDER = [n+j for n in range(48) for j in (0,48)]+list(range(96,104))
CUTS = {96:'aw',97:'w',98:'write_wait',99:'read_wait',100:'b',101:'r'}


class Violation(Exception):
    pass


def expect(ok,label):
    if not ok:
        raise Violation(label)


def number(raw,base=16):
    if 'x' in raw.lower() or 'z' in raw.lower():
        raise Violation('undefined_output')
    return int(raw,base)


def replay(log):
    lines = [s.split() for s in log.splitlines() if s.startswith('C ')]
    end = [s for s in log.splitlines() if s in ('WATCHDOG','CAPTURE_DONE')]
    require(len(end)==1 and len(lines)>0 and all(len(r)==23 and int(r[2])==i
           for i,r in enumerate(lines,1)),'Incomplete cycle evidence')
    groups = []
    for row in lines:
        n = int(row[1])
        if not groups or n!=groups[-1][0]:
            groups.append((n,[]))
        groups[-1][1].append(row)
    require([k for k,_ in groups]==ORDER[:len(groups)],'Stimulus order differs')
    stats = Counter()
    cross = set()
    resets = []
    result = dict(cycles=len(lines),end=end[0],stats=stats,cancellations=resets)
    for n,group in groups:
        wr = n<48 or n in (96,97,98,100,103)
        pending = {}
        launch = complete = retired = response = None
        blocked = Counter()
        active = None
        idle = False
        reset_count = 0
        wait = 0
        hold = 0
        try:
            for row in group:
                _,_,tick,rst,aw,addr,w,data,st,ar,read_addr,p,pa,pd,ps,prot,err,val,b,br,r,rr,rd = row
                t = int(tick)
                if rst=='0':
                    if reset_count:
                        expect(p[:2]=='00' and b[0]==r[0]=='0','reset_outputs')
                    reset_count+=1
                    if n and not idle:
                        require(n in CUTS,'Unplanned reset')
                        if n in (96,97):
                            require(set(pending)==({'a'} if n==96 else {'w'}) and launch is None,'Missing half')
                        elif n in (98,99):
                            require(wait>=2 and not complete,'Missing APB wait')
                        else:
                            require(complete and hold>=20 and not retired,'Missing stalled response')
                        resets.append(CUTS[n])
                        idle = True
                    continue
                require(rst=='1','Bad reset stimulus')
                if idle or retired:
                    expect(p[:2]=='00' and b[0]==r[0]=='0','activity_after_reset' if idle else 'duplicate')
                    continue
                for kind,bus,value in [('a',aw,[addr]),('w',w,[data,st]),('r',ar,[read_addr])]:
                    if bus[0]!='1':
                        continue
                    blocked[kind]+=1
                    if bus[1]=='1':
                        expect(blocked[kind]<=17,'acceptance_bound')
                        pending[kind] = (t,[int(x,16) for x in value])
                    else:
                        expect(blocked[kind]<=16,'acceptance_bound')
                ready = set(pending)==({'a','w'} if wr else {'r'})
                if ready and not launch:
                    expect(t-max(v[0] for v in pending.values())<=16,'setup_bound')
                expect(p[:2] in ('00','10','11'),'invalid_phase')
                if p[0]=='1':
                    expect(ready and not complete,'orphan_apb')
                    a = pending['a' if wr else 'r'][1][0]
                    expect(p[3]==str(int(wr)) and number(prot)==0,'direction_or_protection')
                    expect(number(pa)==a,'address')
                    if wr:
                        value,mask = pending['w'][1]
                        expect(number(pd)==value,'data')
                        expect(number(ps)==mask,'strobe')
                    else:
                        expect(number(ps)==0,'read_strobe')
                    if not launch:
                        expect(p[1]=='0','missing_setup')
                        launch=t
                        active=(pa,pd,ps,prot)
                        if wr and n<48:
                            gap=pending['a'][0]-pending['w'][0]
                            cross.add(((gap>0)-(gap<0),mask))
                    else:
                        expect(p[1]=='1' and (pa,pd,ps,prot)==active,'access_stability')
                        if p[2]=='1':
                            complete=t
                            status = 2*int(err)
                            expected = int(val,16)
                            stats['completions']+=1
                        else:
                            wait+=1
                elif launch and not complete:
                    raise Violation('lost_access')
                target,other = (b,r) if wr else (r,b)
                expect(other[0]=='0','response_owner')
                if target[0]=='1':
                    expect(bool(complete),'early_response')
                    expect(number(br if wr else rr,2)==status,'error_mapping')
                    if not wr:
                        expect(number(rd)==expected,'read_data')
                    response=t
                    if target[1]=='1':
                        retired=t
                    else:
                        hold+=1
                else:
                    expect(not response,'response_withdrawn')
                    if complete:
                        expect(t-complete<16,'response_bound')
        except Violation as exc:
            return dict(result,first_violation=str(exc),transaction=n,cycle=t,write_cross=len(cross))
        if end[0]=='WATCHDOG' and group is groups[-1][1]:
            return dict(result,first_violation=None,unresolved=True,write_cross=len(cross))
        require(reset_count==(3 if n in CUTS or n==0 else 0),'Reset count changed')
        if n not in CUTS:
            require(retired and wait==(21 if n%2 else 2) and hold in (21,22),'Coverage incomplete')
            stats['retired']+=1
    require(end==['CAPTURE_DONE'] and len(groups)==104 and len(cross)==48
            and resets==list(CUTS.values()) and stats=={'retired':98,'completions':100},'Incomplete coverage')
    return dict(result,first_violation=None,unresolved=False,write_cross=len(cross))
