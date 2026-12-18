from unittest import TestCase
from research.phase_iv.sources import components


class Views(TestCase):
    def test_transitive_collision(self):
        def item(start,delivery,parents=()):
            return dict(start={start},delivery={delivery},parents=parents)
        r = {'p':item('s0','s1'),'q':item('s1','s2'),'r':item('s3','s4',('q',)),
             'u':item('s5','s6',('not-in-pool',))}
        self.assertEqual(len(set(components(r,('start',)).values())),3)
        links = components(r,('start','delivery'))
        self.assertEqual(links['p'],links['r'])
        self.assertNotEqual(links['u'],links['q'])
