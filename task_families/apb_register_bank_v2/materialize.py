"""Assemble multiple reviewed register controls into one frozen compilation.

Only trusted producer outputs are accepted, never arbitrary candidate RTL.
Each simulation selects exactly one contract/control. No result is reused.
The unchanged pin checker and byte-oriented anchors remain task-specific.
"""
import hashlib
import json
from pathlib import Path
from task_families.apb_register_v2.generate import inputs
from task_families.apb_register_v1.generate import PORTS
from task_families.apb_register_v1.verification import anchors_sv, scenarios


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def materialize(packages, out, seed=37, random_count=24):
    if not 1 <= len(packages) <= 32:
        raise ValueError('One to32 trusted packages required')
    checked = [(Path(p), inputs(p)) for p in packages]
    if len({c['task_id'] for _, (c, _) in checked}) != len(checked):
        raise ValueError('Duplicate task identity')
    rows = []
    for p, (c, meta) in checked:
        for source in meta['references'] + meta['negative_controls']:
            rows.append(dict(package=p, contract=c, source=source,
                             positive=source in meta['references']))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out/'sources').mkdir()
    config = 'integer REG_COUNT, ACCESS_WAITS; integer bank_selection;\n'
    config += 'initial begin\n if(!$value$plusargs("bank=%d",bank_selection)) $fatal(1,"PB_INFRA missing bank");\n case(bank_selection)\n'
    for i, r in enumerate(rows):
        c=r['contract'];config += '%d:begin REG_COUNT=%d; ACCESS_WAITS=%d; end\n' % (i,len(c['registers']),c['wait_cycles'])
    config += 'default:$fatal(1,"PB_INFRA invalid bank"); endcase\nend\n'
    for field, name in [('address','reg_address'),('reset','reset_word'),('write_mask','write_mask'),('access','mode')]:
        config += 'function automatic logic[31:0] %s(input integer i);\n case(bank_selection)\n' % name
        for j,r in enumerate(rows):
            config += '%d:case(i)\n' % j
            for k,reg in enumerate(r['contract']['registers']):
                value=reg[field] if field!='access' else {'rw':0,'ro':1,'w1c':2}[reg[field]]
                config += "%d:return 32'h%08x;\n" % (k,value)
            config += "default:return 32'hx; endcase\n"
        config += "default:return 32'hx; endcase\nendfunction\n"
    anchors='initial begin\n wait(REG_COUNT>0);\n case(bank_selection)\n'
    dut=PORTS+'integer selection;\ninitial begin\n if(!$value$plusargs("bank=%%d",selection)) $fatal(1,"PB_INFRA missing bank");\n if(selection<0 || selection>=%d) $fatal(1,"PB_INFRA invalid bank");\nend\n' % len(rows)
    dut+='initial begin #1; $display("PB_BANK_SELECTED index=%0d",selection); end\n'
    dut+='wire [31:0] data[0:%d]; wire [0:%d] ready,err;\n' % (len(rows)-1,len(rows)-1)
    sources=[]; manifest_rows=[]
    for i,r in enumerate(rows):
        raw=(r['package']/r['source']).read_text()
        if raw.count('module bridge(')!=1:
            raise ValueError('Expected reviewed producer module')
        (out/('sources/%d.sv'%i)).write_text(raw)
        sources.append(raw.replace('module bridge(', 'module control_%d('%i,1))
        dut+='control_%d d%d(clk,rst_n && selection==%d,psel && selection==%d,penable,pwrite,paddr,pwdata,pstrb,data[%d],ready[%d],err[%d]);\n' % (i,i,i,i,i,i,i)
        a=anchors_sv(r['contract']);anchors+='%d:begin\n'%i+a[len('initial begin\n'):-len('end\n')]+'end\n'
        vectors=scenarios(r['contract'],seed,random_count)
        (out/('vectors-%d.txt'%i)).write_text(''.join('%d %08x %08x %x\n'%tuple(x) for x in vectors))
        manifest_rows.append(dict(index=i,task_id=r['contract']['task_id'],contract=r['contract'],source=r['source'],source_sha256=sha(r['package']/r['source']),positive=r['positive'],transfers=sum(x[0]!=2 for x in vectors),resets=1+sum(x[0]==2 for x in vectors),package_manifest_sha256=sha(r['package']/'manifest.json')))
    dut+='always_comb begin prdata=data[selection];pready=ready[selection];pslverr=err[selection];end\nendmodule\n'
    anchors+='default:$fatal(1,"PB_INFRA invalid anchor bank");endcase\nend\n'
    original=Path(__file__).parents[1]/'apb_register_v2/tb.sv.in'
    tb=original.read_text()
    # Only allocation changes: all loops still use the selected exact count.
    if tb.count('[REG_COUNT]')!=3:raise ValueError('Checker layout changed')
    tb=tb.replace('[REG_COUNT]','[4]')
    for name,text in [('candidate.sv',dut+'\n'.join(sources)),('tb.sv',tb),('register_config.svh',config),('oracle_anchors.svh',anchors)]:
        (out/name).write_text(text)
    result=dict(schema='trusted-register-shared-build-v2',rows=manifest_rows,seed=seed,random_count=random_count,
                checker_sha256=sha(original),assembler_sha256=sha(__file__),files={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file()},admitted=False)
    (out/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
