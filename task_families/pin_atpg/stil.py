"""Emit parallel, fully specified two-vector capture calls. No scan chains."""
import re
from research.phase_ii.audit import require


def emit(pins,outputs,patterns):
    names = list(pins)+list(outputs)
    require(pins and outputs and len(set(names))==len(names)
            and all(re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',p) for p in names),'Invalid interface')
    inputs = ' + '.join(f'"{x}"' for x in pins)
    observed = ' + '.join(f'"{x}"' for x in outputs)
    ports = ' '.join(f'"{x}" In;' for x in pins)+' '+' '.join(f'"{x}" Out;' for x in outputs)
    lines = [f"""STIL 1.0;
Signals {{ {ports} }}
SignalGroups {{
 "drive" = '{inputs}';
 "observe" = '{observed}';
}}
Timing {{
 WaveformTable bench {{
  Period '50ns';
  Waveforms {{
   "drive" {{ Z {{ '0ns' Z; }} }}
   "drive" {{ N {{ '0ns' N; }} }}
   "observe" {{ T {{ '0ns' X; '30ns' T; }} }}
   "drive" {{ 0 {{ '0ns' D; }} }} "drive" {{ 1 {{ '0ns' U; }} }}
   "observe" {{ L {{ '0ns' X; '30ns' L; }} }} "observe" {{ H {{ '0ns' X; '30ns' H; }} }} "observe" {{ X {{ '0ns' X; }} }}
  }}
 }}
}}
PatternBurst suite {{ PatList {{ vectors; }} }}
PatternExec {{ PatternBurst suite; }}
Procedures {{
 capture {{
  W bench;
  C {{ "observe"={'X'*len(outputs)}; }}
  "forcePI": V {{ "drive"={'#'*len(pins)}; }}
  "measurePO": V {{ "observe"={'#'*len(outputs)}; }}
 }}
}}
Pattern vectors {{
 W bench;
 C {{ "drive"={'0'*len(pins)}; "observe"={'X'*len(outputs)}; }}"""]
    for pin,out in patterns:
        require(len(pin)==len(pins) and len(out)==len(outputs) and set(pin+out)<={'0','1'},
                'Expected complete binary vector')
        value = out.replace('0','L').replace('1','H')
        lines.append(f' Call capture {{ "drive"={pin}; "observe"={value}; }}')
    require(len(lines)>1,'No vectors')
    return '\n'.join(lines)+'\n}\n'
