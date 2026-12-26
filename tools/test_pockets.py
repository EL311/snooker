"""Regression shots through all six openings, a jaw rejection and a second ball."""

import math
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from physics import simulate
from drops import K, X, Y, R, SNOOKER, pocket, SIDE


class PocketTest(unittest.TestCase):
    def shoot(self, i, j, held=None):
        x = i * (X - 0.29 * K)
        y = j * (Y - 0.29 * K)
        aim = dict(x=x, y=y, speed=1.65, side=0, high=0, angle=math.degrees(math.atan2(j, i)))
        left, e, frames, lines = simulate({0: (x, y)}, aim, held)
        self.assertIn(0, e.sunk)
        self.assertNotIn(0, left)
        track = [f[0] for f in frames if len(f[0]) == 3]
        self.assertGreater(len(track), 7)
        self.assertLess(track[-1][2], (-0.09 if held else -0.29) * K)
        self.assertEqual(track[-1], track[-2])
        if not held:
            self.assertTrue(any(v[2] > u[2] for u, v in zip(track, track[1:])))
        return track

    def test_six(self):
        for i in [-1, 0, 1]:
            for j in [-1, 1]:
                with self.subTest(i=i, j=j):
                    self.shoot(i, j)

    def test_multiple(self):
        a = self.shoot(1, 1)
        b = self.shoot(1, 1, {1: a[-1]})
        self.assertGreaterEqual(math.dist(a[-1], b[-1]), 2 * R - 0.0001)
        if SNOOKER:
            self.assertGreater(a[0][0] - a[-1][0], 0.72 * K)

    def test_full_collector(self):
        held = {}
        for n in range(15 if SNOOKER else 10):
            track = self.shoot(1, -1, held)
            for ball in held.values():
                self.assertGreaterEqual(math.dist(ball, track[-1]), 2 * R - 0.0001)
            held[n + 1] = track[-1]

    def test_rejection(self):
        b = [SIDE - 0.002, Y - R * 0.9, 0, 1]
        self.assertEqual(pocket(b), "jaw")
        self.assertLess(b[3], 0)


if __name__ == "__main__":
    unittest.main()
