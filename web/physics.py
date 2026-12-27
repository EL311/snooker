"""Host layout and cue controls. All shot dynamics run inside standalone Kit."""

import math

from kit_client import simulate

RATE = 30


def default_aim(p, g):
    x, y = p.get(0, (0, 0))
    nom = 21 if g.phase == 0 else 0
    target = nom or (min((i for i in p if 0 < i <= 15), default=1) if g.phase == 1 else g.phase)
    if g.opening:
        target = 11
    a, b = p.get(target, (0, 0))
    return dict(
        angle=math.degrees(math.atan2(b - y, a - x)),
        speed=3.6 if g.opening else 2.4,
        side=0,
        high=0,
        x=x,
        y=y,
        nom=nom,
    )
