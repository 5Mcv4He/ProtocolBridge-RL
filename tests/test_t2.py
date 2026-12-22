import math,unittest
from pathlib import Path
from importlib.util import find_spec
if find_spec('mlx'):
    import mlx.core as mx
    import mlx.nn as nn
    from research.phase_t2.agent import pack,pick,logp,objective
    from research.phase_t2.learn import logistic,advantage,summed,batch
    from research.phase_t2.rubric import prefer
    from research.phase_t2.lab import adjudicate,bonus
    from research.phase_t2.panel import gold,emulate
    from research.phase_t2.rubric import version

@unittest.skipUnless(find_spec('mlx'),'MLX')
class Checks(unittest.TestCase):
    def test_sign(self):
        def f(v):return logistic(v,.1,1)
        self.assertAlmostEqual(f(mx.array(0.)).item(),math.log(2),6)
        self.assertAlmostEqual(mx.grad(f)(mx.array(0.)).item(),-.05,6)
        self.assertGreater(f(mx.array(-1.)).item(),f(mx.array(1.)).item())
        self.assertAlmostEqual(sum(advantage([.5,1,1,0])),0)
        self.assertEqual(advantage([0,0,0,0]),[0]*4)

    def test_mask(self):
        class Tiny(nn.Module):
            def __init__(self):
                super().__init__()
                self.model=nn.Embedding(13,6)
                self.lm_head=nn.Linear(6,13)
                self.args=type('Args',(),{'tie_word_embeddings':False})
        m=Tiny()
        p=[2,5,6]
        actions=[[7,3,4],[8,4]]
        z=summed(m,batch(p,[dict(tokens=a)for a in actions]))
        for i,a in enumerate(actions):
            logits=m.lm_head(m.model(mx.array(p+a)))
            ce=nn.losses.cross_entropy(logits[len(p)-1:-1],mx.array(a)).sum()
            self.assertAlmostEqual(z[i].item(),-ce.item(),5)
        one=pack([[1,2],[2,8,3]],[1,2,3,4])
        two=pack([[1,2,1,10,9],[2,8,3,2,11]],[5,6])
        self.assertEqual(logp(m,one).shape,(2,4))
        _,g=nn.value_and_grad(m,objective)(m,one,two,[0,1],[1,1],[1.,-1.])
        self.assertEqual(mx.abs(g['model']['weight'][10]).sum().item(),0)
        self.assertGreater(mx.abs(g['model']['weight'][9]).sum().item(),0)

    def test_abstain(self):
        a=dict(reward=0,errors=2,boundary_errors=0,new_errors=0)
        self.assertFalse(prefer(a,dict(a,errors=1,new_errors=1))[0])
        self.assertFalse(prefer(a,dict(a,reward=None))[0])
        self.assertFalse(prefer(dict(a,reward=1),dict(a,reward=1))[0])

    def test_process(self):
        src=[gold('fifo',i)for i in (0,1)]
        truth=[emulate('fifo',v)for v in src]
        i=next(k for k,(a,b)in enumerate(zip(*truth)) if a!=b)
        row=dict(rtl=src,hidden=0,object='fifo',indices=[i],predictions=[[x[i]for x in truth]])
        o=dict(action=0,value=truth[0][i],version=version(src[0]))
        self.assertTrue(adjudicate(row,o,0)['joint'])
        self.assertFalse(adjudicate(row,o,1)['joint'])
        self.assertFalse(adjudicate(row,dict(o,version='old'),0)['joint'])
        self.assertFalse(adjudicate(row,o,0,[(o['version'],0)])['process'])
        self.assertFalse(bonus(adjudicate(row,o,None),'test'))

@unittest.skipUnless(find_spec('mlx'),'T1 dependencies')
class EditAudit(unittest.TestCase):
    def test_version_and_noop(self):
        from research.phase_t2.edits import inspect_change
        row=dict(object='fifo',index=0,initial='assign accept = push;')
        correct='assign accept = push & ~full;'
        def check(candidate,submission=None,prior=()):
            return inspect_change(row,candidate,version(candidate),
                    candidate if submission is None else submission,prior,None)
        self.assertTrue(check(correct)['accepted'])
        self.assertFalse(check(correct,prior=[emulate('fifo',correct)])['progress'])
        self.assertFalse(check('assign accept = ~~push;')['progress'])
        self.assertFalse(check(correct,'')['accepted'])
        self.assertFalse(check(correct,correct+' ')['accepted'])
        self.assertFalse(check('bad')['valid'])
        trap=check('assign accept = push & ~full & pop;')
        self.assertTrue(trap['first_fixed'])
        self.assertGreater(trap['regressions'],0)
        self.assertFalse(trap['progress'])
