"""Shared routing policy for the experimental heading-aware A* kernel.

Costs are in grid-step units, not electrical or electromagnetic measurements.
In1.Cu is not a routable layer in this experiment. Per-net permissions remain
with the caller; the cost policy cannot authorize a forbidden layer.
"""
import ctypes
import json
import math
from pathlib import Path

import numpy as np

LAYERS = ('F.Cu', 'B.Cu', 'In2.Cu')
D = Path(__file__).resolve().parent


class LayerPolicy:
    def __init__(self, config):
        self.weights = tuple(float(config['layer_costs'][k]) for k in LAYERS)
        self.via = float(config['via_cost'])
        self.inner_via = float(config['inner2_via_extra'])
        self.bend = float(config['bend_cost'])
        self.extra_turn = float(config['extra_45_degree_turn_cost'])
        values = (*self.weights, self.via, self.inner_via, self.bend, self.extra_turn)
        if not all(math.isfinite(x) for x in values):
            raise ValueError('Nonfinite routing cost')
        if not (0 < self.weights[0] == self.weights[1] < self.weights[2]):
            raise ValueError('Equal positive outer costs and higher In2 cost required')
        if self.via <= 0 or min(self.inner_via, self.bend, self.extra_turn) < 0:
            raise ValueError('Invalid transition costs')
        self.values = np.ascontiguousarray(values, dtype=np.float32)
        if not np.isfinite(self.values).all() or not (0 < self.values[0] == self.values[1] < self.values[2]) or self.values[3] <= 0:
            raise ValueError('Costs must remain valid in float32')

    @classmethod
    def load(cls, path=D / 'layer_policy.json'):
        return cls(json.loads(Path(path).read_text()))

    def score(self, path):
        """Use the same distance, transition and heading cost as the kernel."""
        heading = None
        cost = 0.
        for a, b in zip(path, path[1:]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            if a[2] != b[2]:
                if dx or dy:
                    raise ValueError('Layer transition must be at one location')
                cost += self.via + (self.inner_via if 2 in (a[2], b[2]) else 0)
                heading = None
                continue
            if not (max(abs(dx), abs(dy)) == 1):
                raise ValueError('Expected uncompressed unit-grid path')
            k = round(math.atan2(dy, dx) / (math.pi/4)) % 8
            if heading is not None:
                turn = min(abs(k-heading), 8-abs(k-heading))
                if turn:
                    cost += self.bend + self.extra_turn*(turn-1)
            cost += math.hypot(dx, dy)*self.weights[a[2]]
            heading = k
        return cost


def bind_router(library, policy):
    """Return the original Python call shape, with explicit shared cost data."""
    kernel = ctypes.CDLL(str(library)).route_with_policy
    u8 = np.ctypeslib.ndpointer(dtype=np.uint8, flags='C_CONTIGUOUS')
    i32 = np.ctypeslib.ndpointer(dtype=np.int32, flags='C_CONTIGUOUS')
    f32 = np.ctypeslib.ndpointer(dtype=np.float32, flags='C_CONTIGUOUS')
    kernel.argtypes = [u8, u8] + [ctypes.c_int]*9 + [i32, ctypes.c_int, f32]
    kernel.restype = ctypes.c_int

    def run(*args):
        return kernel(*args, policy.values)

    return run


def endpoint_layers(pad, permission):
    """0=front only; 1=outer layers; 2=outer plus secondary inner layer.

    A plated contact can start or end directly on any permitted layer.
    Ordinary SMD pads are still attached to their actual copper side.
    """
    if pad['drill']:
        return tuple(range(permission+1))
    if pad['shape'] == 'b':
        return (1,) if permission else ()
    return (0,)
