"""One build of a closed, reviewed control set. Not an Agent compilation cache."""
import hashlib
import json
from pathlib import Path
from .generate import HERE, PRODUCER_FILES
from .contract import validate


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def materialize(package, out):
    package, out = Path(package), Path(out)
    m = json.loads((package/'manifest.json').read_text())
    if m.get('schema')!='ahb-apb-candidate-v3':raise ValueError('Unknown package schema')
    if m.get('producer_files')!={name:sha(HERE/name) for name in PRODUCER_FILES}:
        raise ValueError('Incomplete or changed producer dependencies')
    c=validate(json.loads((package/'contract.json').read_text()))
    if m['task_id']!=c['task_id']:raise ValueError('Contract identity mismatch')
    required={'contract.json','obligations.json','vectors.txt','spec.md','tb.sv','workspace/bridge.sv'}
    allowed={0:('reference_direct','reference_registered'),1:('address_identity',),2:('lost_strobe',),3:('early_complete',),4:('lost_error',),5:('read_corruption',),6:('inactive_lane_unknown',),7:('reset_preserves_access',),8:('drop_overlapping_request',),9:('initial_template',),10:('address_instead_of_response',),11:('reissue_committed_on_reset',)}
    expected={name for f,names in allowed.items() for name in names if not(f in (2,6) and c['transfer_bytes']==[4])}
    if {r['name'] for r in m['controls']}!=expected:raise ValueError('Incomplete or inapplicable control bank')
    for row in m['controls']:
        if set(row)!={'name','positive','fault','path'} or type(row['fault'])!=int or row['fault'] not in allowed or row['name'] not in allowed[row['fault']]:raise ValueError('Invalid control description')
        if type(row['positive'])!=bool or row['positive']!=(row['fault']==0) or row['path']!='controls/'+row['name']+'.sv':raise ValueError('Invalid source binding')
        required.add(row['path'])
    if set(m['files'])!=required:raise ValueError('Exact necessary source set required')
    if any(sha(package/p)!=h for p,h in m['files'].items()):
        raise ValueError('Generated package source mismatch')
    rows = m['controls']
    if not rows or len(rows)>16 or len({r['name'] for r in rows})!=len(rows):
        raise ValueError('Bounded unique control identities required')
    sources = [package/r['path'] for r in rows]
    wrapper = sources[0].read_text().split(' localparam logic')[0]
    n = len(rows)
    wrapper += '\n integer selected=-1;\n'
    for signal,width in [('hreadyout',''),('hresp',''),('hrdata','[31:0]'),('psel',''),('penable',''),('pwrite',''),('paddr','[31:0]'),('pwdata','[31:0]'),('pstrb','[3:0]'),('pprot','[2:0]')]:
        wrapper += ' wire %s %s_bank[%d]; assign %s=%s_bank[selected];\n'%(width,signal,n,signal,signal)
    wrapper += ' initial begin if(!$value$plusargs("control=%%d",selected) || selected<0 || selected>=%d)$fatal(1,"PB_INFRA control selector"); $display("PB_CONTROL selected=%%0d",selected);end\n'%n
    inputs=['clk','htrans','haddr','hwdata','hwrite','hsize','pready','pslverr','prdata']
    outputs=['hreadyout','hresp','hrdata','psel','penable','pwrite','paddr','pwdata','pstrb','pprot']
    for i,source in enumerate(sources):
        connections=['.%s(%s)'%(s,s) for s in inputs]
        connections += ['.rst_n(rst_n && selected==%d)'%i,'.hsel(hsel && selected==%d)'%i]
        connections += ['.%s(%s_bank[%d])'%(s,s,i) for s in outputs]
        wrapper += ' control_%d dut_%d(%s);\n'%(i,i,','.join(connections))
    wrapper += 'endmodule\n'
    for i,p in enumerate(sources):
        text=p.read_text()
        if text.count('module bridge(')!=1:
            raise ValueError('Expected one module declaration')
        wrapper += text.replace('module bridge(','module control_%d('%i,1)
    out.mkdir(parents=True,exist_ok=False)
    (out/'bank.sv').write_text(wrapper)
    for name in ['tb.sv','vectors.txt','contract.json']:
        (out/name).write_bytes((package/name).read_bytes())
    result=dict(schema='ahb-conversion-control-bank-v3',requests=m['requests'],apb_transfers=m['apb_transfers'],errors=m['errors'],
                rows=[dict(index=i,name=r['name'],positive=r['positive'],fault=r['fault'],source_sha256=sha(sources[i])) for i,r in enumerate(rows)],
                package_manifest_sha256=sha(package/'manifest.json'),admitted=False)
    result['wait_edges']=sum(i%3 for i,line in enumerate((out/'vectors.txt').read_text().splitlines()) if int(line.split()[4]))
    result['files']={p.name:sha(p) for p in sorted(out.iterdir())}
    (out/'bank.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
