"""Deterministic kernel-level layer-policy regression cases."""
import copy
import json
import math
import unittest
from pathlib import Path

import numpy as np
from layer_policy import LayerPolicy, bind_router, endpoint_layers

D = Path(__file__).resolve().parent

class LayerPolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((D/'layer_policy.json').read_text())
        self.policy = LayerPolicy(self.config)
        self.block = np.zeros((3, 41, 151), dtype=np.uint8)
        self.via = np.ones((41, 151), dtype=np.uint8)

    def run_path(self, start, end, permission=2, policy=None):
        _, h, w = self.block.shape
        buf = np.zeros(10000, np.int32)
        run = bind_router(D/'router.so', policy or self.policy)
        n = run(self.block, self.via, w, h, *start, *end, permission, buf, len(buf))
        return [(int(i%w), int(i%(w*h)//w), int(i//(w*h))) for i in buf[:n]]

    def test_equal_outer_layers(self):
        a = self.run_path((10,20,0), (140,20,0))
        b = self.run_path((10,20,1), (140,20,1))
        self.assertEqual([p[:2] for p in a], [p[:2] for p in b])
        self.assertEqual(self.policy.score(a), self.policy.score(b))
        self.assertEqual({p[2] for p in a}, {0})
        self.assertEqual({p[2] for p in b}, {1})

    def test_prefer_other_outer_layer_over_inner(self):
        self.block[0,:,60:90] = 1
        a = self.run_path((10,20,0), (140,20,0))
        self.assertEqual({p[2] for p in a}, {0,1})
        self.block = self.block[[1,0,2]].copy()
        b = self.run_path((10,20,1), (140,20,1))
        self.assertEqual({p[2] for p in b}, {0,1})
        self.assertAlmostEqual(self.policy.score(a), self.policy.score(b))

    def test_inner_when_both_outer_layers_blocked(self):
        self.block[:2,:,60:90] = 1
        self.assertEqual(self.run_path((10,20,0), (140,20,0),1), [])
        a = self.run_path((10,20,0), (140,20,0),2)
        self.assertIn(2, {p[2] for p in a})
        self.assertTrue(all(not self.block[l,y,x] for x,y,l in a))

    def test_no_inner_for_outer_only_net(self):
        self.block[:2,:,60:90] = 1
        self.assertEqual(self.run_path((10,20,0),(140,20,0),1), [])
        self.assertEqual(self.run_path((10,20,2),(140,20,2),1), [])
        self.assertEqual(self.run_path((10,20,1),(140,20,1),0), [])
        self.assertEqual(endpoint_layers({'drill':.2,'shape':'c'},0),(0,))
        self.assertEqual(endpoint_layers({'drill':.2,'shape':'c'},1),(0,1))
        self.assertEqual(endpoint_layers({'drill':.2,'shape':'c'},2),(0,1,2))

    def test_score_includes_bends_and_inner_surcharge(self):
        path = [(0,0,0),(1,0,0),(2,1,0),(2,1,2),(3,1,2),(3,1,1),(4,1,1)]
        want = 1+math.sqrt(2)+5+42+1.65+42+1
        self.assertAlmostEqual(self.policy.score(path), want)

    def test_invalid_policy(self):
        c=copy.deepcopy(self.config);c['layer_costs']['B.Cu']=1.05
        with self.assertRaises(ValueError):LayerPolicy(c)
        c=copy.deepcopy(self.config);c['layer_costs']['In2.Cu']=1.
        with self.assertRaises(ValueError):LayerPolicy(c)
        c=copy.deepcopy(self.config);c['via_cost']=float('nan')
        with self.assertRaises(ValueError):LayerPolicy(c)

    def test_configured_cost_changes_route_choice(self):
        self.block=np.zeros((3,201,151),dtype=np.uint8)
        self.via=np.ones((201,151),dtype=np.uint8)
        self.block[0,:,60:90]=1
        self.block[1,2:,60:90]=1
        a=self.run_path((10,100,0),(140,100,0))
        c=copy.deepcopy(self.config);c['layer_costs']['In2.Cu']=15.
        c['inner2_via_extra']=100.
        b=self.run_path((10,100,0),(140,100,0),policy=LayerPolicy(c))
        self.assertIn(2,{p[2] for p in a})
        self.assertNotIn(2,{p[2] for p in b})
        self.assertTrue(b)
        self.assertLessEqual(self.policy.score(a),self.policy.score(b)+1e-4)

if __name__=='__main__':unittest.main()
