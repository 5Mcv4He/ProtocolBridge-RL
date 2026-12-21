"""Tiny numerical tests of the actual update functions. No model download."""
import importlib.util
from types import SimpleNamespace
import unittest


@unittest.skipUnless(importlib.util.find_spec('mlx') and importlib.util.find_spec('mlx_lm'),'MLX required')
class Training(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mlx.core as mx
        cls.device=mx.default_device()
        mx.set_default_device(mx.cpu)

    @classmethod
    def tearDownClass(cls):
        import mlx.core as mx
        mx.set_default_device(cls.device)

    def test_advantages(self):
        from research.phase_t1.online import rewards
        items=[dict(reward=y,total=32,errors=e,boundary=4,boundary_errors=b)
               for y,e,b in [(1,0,0),(0,1,1),(0,1,0),(None,None,None)]]
        self.assertEqual(rewards(items,'strict')[1],[1,-.5,-.5,None])
        for n in [2,3]:
            self.assertAlmostEqual(rewards(items[:n],'mean')[1][0],(n-1)/n)
        values,adv=rewards(items,'dense')
        self.assertGreater(values[2],values[1])
        self.assertAlmostEqual(sum(adv[:3]),0)
        self.assertEqual(rewards(items[-2:],'strict')[1],[None,None])
        self.assertEqual(rewards([items[1]]*4,'strict')[1],[0]*4)

    def test_shift_padding_and_direction(self):
        import mlx.core as mx
        import mlx.nn as nn
        from research.phase_t0.train import answer_loss
        from research.phase_t1.online import batch,losses,objective
        class Tiny(nn.Module):
            def __init__(self):
                super().__init__()
                self.model=nn.Embedding(5,5)
                self.model.weight=mx.eye(5)
                self.args=SimpleNamespace(tie_word_embeddings=False)
                self.lm_head=nn.Linear(5,5,bias=False)
                self.lm_head.weight=mx.roll(mx.eye(5),1,axis=0)*4
        net=Tiny()
        data=batch([0,1],[dict(tokens=[2,3]),dict(tokens=[4])])
        actual=losses(net,data).tolist()
        self.assertAlmostEqual(actual[0],answer_loss(net,[0,1,2,3],2).item(),places=6)
        self.assertAlmostEqual(actual[1],answer_loss(net,[0,1,4],2).item(),places=6)
        self.assertAlmostEqual(actual[1]-actual[0],4.,places=5)
        loss,g=nn.value_and_grad(net,objective)(net,data,mx.array([1.,-1.]),2)
        self.assertAlmostEqual(loss.item(),-2.,places=5)
        self.assertLess(g['lm_head']['weight'][2,1].item(),0)
        self.assertGreater(g['lm_head']['weight'][4,1].item(),0)
        self.assertEqual(g['lm_head']['weight'][:,0].abs().sum().item(),0)

    def test_clipping_and_update(self):
        import mlx.core as mx
        import mlx.nn as nn
        import mlx.optimizers as optim
        from research.phase_t1.fit import update
        net=nn.Linear(2,1,bias=False)
        opt=optim.Adam(learning_rate=1e-4)
        row=update(net,opt,dict(weight=mx.array([[3.,4.]])),1.)
        self.assertAlmostEqual(row['grad_l2'],5.)
        self.assertAlmostEqual(row['clipped_l2'],1.)
        self.assertGreater(row['delta_l2'],0.)
        self.assertEqual(row['step'],1)

    def test_exposure(self):
        from research.phase_t1.fit import order_for
        first=order_for(192,21,2,'shuffle')
        self.assertEqual(first[:192],order_for(192,21,1,'shuffle'))
        self.assertEqual(sorted(first[192:]),list(range(192)))
        self.assertNotEqual(first,order_for(192,22,2,'shuffle'))


if __name__=='__main__':
    unittest.main()
