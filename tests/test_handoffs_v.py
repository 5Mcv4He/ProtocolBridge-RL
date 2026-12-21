import unittest
from research.phase_v import handoffs
from task_families.capture_handoff import design as d,score


class Commit(unittest.TestCase):
    def test_measured_voltage(self):
        handoffs.calibration()
        for x in handoffs.read(handoffs.APERTURES):
            p = d.Handoff(d.LINE,'one_keep',False)
            path = (660,1300,1850).index(x['resistance'])
            launch = (0,0,0,1,1,path,x['capacitance']-1,x['aperture']-2,11)
            empty = (0,)*9
            initial = (1,)+empty[1:]
            result = list(score.predict(p,[initial,launch,empty,empty]))
            self.assertEqual(result[-1][4],22+int(x['sample_v']>.5))
            result = list(score.predict(p,[initial,launch,(0,1)+empty[2:],empty]))
            self.assertEqual(result[-1],(0,)*6)

    def test_partial_page_cancel_and_restart(self):
        reset = (1,0,0,0,0,0)
        data = [(0,0,0,1,int(i==0),v) for i,v in enumerate((167,1,6,9,167^1^6^9))]
        seq = [reset,*data[:2],*data,reset[1:]+(0,)]
        for rule in ('restart','ignore'):
            p = d.Handoff(d.PAGE,rule+'_keep',False)
            rows = list(score.predict(p,seq))
            self.assertEqual(rows[-1][4],15 if rule=='restart' else 0)
            broken = [reset,*data[:4],(0,1,0,1,0,0),*data[-1:]]
            self.assertEqual(list(score.predict(p,broken))[-1],(0,)*6)

    def test_modes(self):
        for f in (d.PAGE,d.LINE):
            variants = [d.Handoff(f,m,False) for m in d.modes(f)]
            for opts in score.STAGES.values():
                for v in variants:
                    seq = list(score.drivers(v,*opts))
                    self.assertEqual(len({tuple(score.predict(p,seq)) for p in variants}),4)
