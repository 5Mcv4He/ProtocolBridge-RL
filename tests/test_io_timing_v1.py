import unittest

from task_families.io_timing_v1 import jobs, gate, bank


class IoTiming(unittest.TestCase):
    def test_delivery(self):
        for k,role,raw,reward in gate.controls():
            if reward is None:
                with self.assertRaises(ValueError):
                    jobs.render(raw)
                continue
            content = jobs.render(raw)
            self.assertEqual(len(content.splitlines()),8)
            if reward:
                self.assertIn(b'set_output_delay -clock sample -min -0.120 [get_ports y]',content)
                self.assertIn(b'set_input_delay -clock sample -max 0.520 [get_ports b]',content)
        for sample in ('[4,3]','[-3001,3]','[false,2]','[0,1.0]','[0,NaN]','[2,2,2]'):
            with self.assertRaises(ValueError):
                jobs.parse(('{"a":'+sample+',"b":[0,0],"y":[0,0],"z":[0,0]}').encode())

    def test_observer(self):
        dc = 'Version O-2018.06-SP1 for linux64\n'+''.join(f'PB_{k}=1\n' for k in
            ['ANALYZE','LINK','DESIGN','COMPILE'])+'PB_LATCHES=0\nPB_DC_DONE=1\n'
        net = ('module bridge(clk,a,b,y,z); input clk,a,b; output y,z; '
               'FD1 y_reg(.D(a),.CP(clk),.Q(y)); FD1 z_reg(.D(b),.CP(clk),.Q(z)); endmodule')
        log = 'Version O-2018.06-SP1 for linux64\n'
        for name in ['class','ports']:
            log+=f'Error: Library {name} does not have a complete set of trip-point thresholds. (DBR-207)\n'
        log+='PB_CLOCK 10.000000\nPB_FLOPS 2\n'
        source = next(gate.controls())[2]
        for state in ['zero','delivered']:
            for key,(start,end) in bank.PATHS.items():
                for i,mode in enumerate(['min','max']):
                    slack = 0 if state=='zero' else jobs.parse(source)[key][i]*(-1 if i else 1)/1000
                    log+=f'PB_PATH {state} {key} {mode} {start} {end} {slack}\n'
        log+='PB_DONE\n'
        self.assertEqual(bank.audit(dc,log,net,source,'public')['reward'],1)
        for changed in [log.replace('PB_DONE',''),log+'Error: missing pin\n',log.replace('z_reg/D','y_reg/D'),
                        log.replace('0.11\n','0.12\n'),log.replace('0.11\n','nan\n'),
                        log.replace('PB_CLOCK 10','PB_CLOCK 8'),log.replace(' min ',' max ')]:
            with self.assertRaises(ValueError):
                bank.audit(dc,changed,net,source,'public')
        with self.assertRaises(ValueError):
            bank.audit(dc,log,net.replace('.D(b)','.D(a)'),source,'public')

    def test_field_boundaries(self):
        from task_families.io_timing_v1 import feedback
        from hashlib import sha256
        source = next(b for k,_,b,_ in gate.controls() if k=='setup')
        r = dict(source_sha256=sha256(source).hexdigest(),evaluation_role='public',
                 schema='io-constraint-v1',goal=bank.GOAL,verification_complete=True,
                 checks=8,period_ns=10,applied_ps=jobs.parse(source),reward=0,category='transaction_mismatch')
        self.assertEqual(feedback.diagnostic(None,bank.GOAL,source,r),dict(mismatched=['z.max']))
        for patch in [dict(checks=7),dict(evaluation_role='terminal'),dict(evaluation_role='heldout'),
                      dict(applied_ps=bank.TARGET),dict(source_sha256='unrelated')]:
            with self.assertRaises(ValueError):
                feedback.diagnostic(None,bank.GOAL,source,dict(r,**patch))
