import unittest, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from rules import Rack, Events, layout, settle, SPOTS, placement_error, BAULK, ARC
from server import Table


def stroke(g, p, hit, *sunk, nom=0):
    a = dict(x=p[0][0], y=p[0][1], nom=nom)
    return settle(
        g, p, a, ({n: q for n, q in p.items() if n not in sunk}, Events(hit, set(sunk)), None, None)
    )


class Test(unittest.TestCase):
    def test_147(self):
        p = layout()
        g = Rack()
        for n in range(1, 16):
            p = stroke(g, p, n, n)
            self.assertEqual(g.phase, 0)
            p = stroke(g, p, 21, 21, nom=21)
            self.assertEqual(p[21], SPOTS[21])
        for n in range(16, 22):
            self.assertEqual(g.phase, n)
            p = stroke(g, p, n, n)
        self.assertEqual((g.winner, g.run, g.points), (1, 147, [147, 0]))

    def test_multi(self):
        g = Rack()
        p = stroke(g, layout(), 1, 1, 3, 4)
        self.assertEqual(g.points, [3, 0])
        p = stroke(g, p, 19, 19, 0, 21, nom=19)
        self.assertEqual(g.points, [3, 7])
        self.assertTrue(g.hand)
        self.assertIn(21, p)
        self.assertIn(19, p)

    def test_black(self):
        g = Rack(phase=21, points=[19, 12])
        p = {0: (0, 0), 21: SPOTS[21]}
        p = stroke(g, p, 0)
        self.assertEqual(g.choice, "black")
        self.assertEqual(g.points, [19, 19])
        self.assertTrue(g.hand)
        p = g.decide("accept", p)
        stroke(g, p, 21, 21)
        self.assertTrue(g.winner)

    def test_free(self):
        g = Rack(free=True)
        p = stroke(g, layout(), 21, 21, 1, nom=21)
        self.assertEqual(g.points, [2, 0])
        self.assertIn(21, p)
        g = Rack(phase=16, free=True)
        p = {0: (0.3, 0.3), **SPOTS}
        p = stroke(g, p, 20, 16, 20, nom=20)
        self.assertEqual(g.points, [2, 0])
        self.assertEqual(g.phase, 17)

    def test_penalties(self):
        for hit, expected in [(0, 4), (16, 4), (19, 5), (20, 6), (21, 7)]:
            g = Rack()
            stroke(g, layout(), hit)
            self.assertEqual(g.points, [0, expected])
        g = Rack(phase=0)
        stroke(g, layout(), 1, nom=21)
        self.assertEqual(g.points, [0, 7])

    def test_no_rail(self):
        g = Rack()
        stroke(g, layout(), 1)
        self.assertEqual((g.points, g.player, g.choice), ([0, 0], 2, ""))

    def test_miss(self):
        g = Rack()
        p = {0: (-0.4, 0.25), 1: (0.4, 0.25), **SPOTS}
        for i in range(3):
            end = stroke(g, p, 0)
            if i < 2:
                self.assertEqual(p, g.decide("restore", end))
        self.assertEqual((g.winner, g.points), (2, [0, 12]))

    def test_d(self):
        self.assertTrue(placement_error(BAULK + 0.01, 0, []))
        self.assertTrue(placement_error(BAULK - ARC - 0.001, 0, []))
        self.assertFalse(placement_error(BAULK - 0.02, 0, []))

    def test_opening(self):
        t = Table()
        self.assertIn(t.preview[1].first, range(1, 16))
        self.assertEqual(len(t.balls), 22)

    def test_spots(self):
        g = Rack(phase=0)
        p = layout()
        p[2] = SPOTS[19]
        p[21] = (0.18, 0)
        p = stroke(g, p, 19, 19, nom=19)
        self.assertEqual(p[19], SPOTS[21])


if __name__ == "__main__":
    unittest.main()
