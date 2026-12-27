"""Run actual USD scenes through Kit, including rigid-body pocket collectors."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from physics import simulate
import rules

R, X, Y = rules.R, rules.X, rules.Y
K = getattr(rules, "K", 1.0)
SNOOKER = K < 1


class PocketTest(unittest.TestCase):
    def shoot(self, i, j, held=None):
        x = i * (X - 0.29 * K)
        y = j * (Y - 0.29 * K)
        aim = dict(x=x, y=y, speed=1.65, side=0, high=0, angle=math.degrees(math.atan2(j, i)))
        left, e, frames, lines = simulate({0: (x, y)}, aim, held)
        self.assertIn(0, e.sunk)
        self.assertNotIn(0, left)
        self.assertGreater(len(frames), 7)
        self.assertLess(frames[-1][0][2], (-0.09 if held else -0.29) * K)
        self.assertLess(math.dist(frames[-1][0][:3], frames[-2][0][:3]), 0.0003)
        self.assertTrue(any(abs(f[0][3]) + abs(f[0][4]) > 0.01 for f in frames))
        return frames[-1]

    def test_six(self):
        for i in [-1, 0, 1]:
            for j in [-1, 1]:
                with self.subTest(i=i, j=j):
                    self.shoot(i, j)

    def test_multiple(self):
        a = self.shoot(1, 1)[0][:3]
        b = self.shoot(1, 1, {1: a})
        self.assertGreaterEqual(math.dist(b[0][:3], b[1][:3]), 2 * R - 0.0003)
        if SNOOKER:
            self.assertGreater(X - a[0], 0.72 * K)

    def test_full_collector(self):
        held = {}
        for n in range(15 if SNOOKER else 10):
            final = self.shoot(1, -1, held)
            self.assertEqual(len(final), n + 1)
            held = {i or n + 1: p[:3] for i, p in final.items()}
            for i, p in held.items():
                for j, q in held.items():
                    if i < j:
                        self.assertGreater(math.dist(p, q), 2 * R - 0.001)

    def test_rejection(self):
        x, y = 0.063 * K, Y - 0.22 * K
        aim = dict(x=x, y=y, speed=1, side=0, high=0, angle=90)
        _, events, frames, _ = simulate({0: (x, y)}, aim)
        self.assertFalse(events.sunk)
        self.assertGreater(max(f[0][1] for f in frames) - frames[-1][0][1], 0.03 * K)


if __name__ == "__main__":
    unittest.main()
