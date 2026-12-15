"""Cross-check extended writes only. Ignore arbitration before the counted wire suffix."""
from bisect import bisect_left
import re
from task_families.repair_conditions_v2 import require


def decode(root):
    log = (root/'simulation.log').read_text()
    for label in ('ERROR', 'FATAL'):
        require(re.findall('^UVM_'+label+'.*$', log, re.M) == ['UVM_'+label+' :    0'], 'UVM summary')
    require(not re.search('^(?:Error-|Fatal)', log, re.M), 'Invalid run')
    edges = [(int(t), v) for t, v in re.findall(r'^PB_DOWN (\d+) (.)$', log, re.M)]
    times = [t for t, _ in edges]
    require(times and times == sorted(times), 'Unordered edges')
    records = {'TX': {}, 'RX': {}}
    for f in sorted(root.glob('*.transaction_trace')):
        for line in f.read_text().splitlines():
            if 'EXTENDED_REGISTER_WRITE' not in line:
                continue
            fields = [s.strip() for s in line.strip('|').split('|')]
            begin, end, direction, command, mode, target, _, ack, address, count, payload = fields
            require(mode == 'EXTENDED_REGISTER_WRITE' and ack == '1', 'Unexpected transaction')
            first, last = int(begin), int(end)
            values = [int(v, 16) for v in re.findall("'h([a-f0-9]+)", payload)]
            size = int(count)
            require(len(values) == size and 1 <= size <= 16 and int(command[1:], 16) == size-1,
                    'Byte count differs')
            addr = int(address.split(', ')[-1].split('(')[0][1:], 16)
            desc = (int(target[1:], 16), size-1, addr, values)
            require(last not in records[direction], 'Duplicate transaction')
            records[direction][last] = desc
            if direction == 'RX':
                require('slave_' in f.name and first < last, 'Expected a slave receiver')
    require(records['TX'] and records['TX'] == records['RX'], 'Transmit/receive pair missing')
    transfers, previous = [], -1
    for end, (target, command, address, payload) in sorted(records['RX'].items()):
        # The RX monitor can include preceding arbitration. Use the recorded end
        # and byte count. Never search the wire for a matching payload.
        stop = bisect_left(times, end)
        start = stop - (13+9+9*len(payload)+3)
        require(start >= previous and start >= 0, 'Overlapping or missing clocks')
        previous = stop
        bits = ''.join(v for _, v in edges[start:stop])
        require(set(bits) <= {'0', '1'} and bits[-3:] == '010', 'Ambiguous wire or tail')
        fields = [bits[:13]] + [bits[i:i+9] for i in range(13, len(bits)-3, 9)]
        require(all(x.count('1') % 2 for x in fields), 'Odd parity mismatch')
        require([int(v[:-1], 2) for v in fields] == [(target << 8) | command, address, *payload],
                'Target, command, address or data mismatch')
        transfers.append([(times[start+22+9*i], int(x[:-1], 2), int(x[-1])) for i, x in enumerate(fields[2:])])
    return transfers
