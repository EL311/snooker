"""WPBSA frame state. Real distances scaled uniformly to the renderer's 2.54-unit bed."""

from dataclasses import dataclass, field
from math import hypot, sqrt, cos, sin, pi
import secrets

K = 2.54 / 3.569
R = 0.02625 * K
X, Y = 1.27, 1.27 * 1.778 / 3.569
D = 2 * R
BAULK = -X + 0.737 * K
ARC = 0.292 * K
SPOTS = {
    16: (BAULK, -ARC),
    17: (BAULK, ARC),
    18: (BAULK, 0),
    19: (0, 0),
    20: (X / 2, 0),
    21: (X - 0.324 * K, 0),
}


def layout():
    p = {0: (BAULK - 0.11, -0.085), **SPOTS}
    i = 1
    for j in range(5):
        for k in range(j + 1):
            p[i] = (X / 2 + D + 0.001 + j * 0.866026 * (D + 0.00002), (k - j / 2) * (D + 0.00002))
            i += 1
    return p


def value(i):
    return max(1, i - 14)


def clear(x, y, objects):
    return all(hypot(x - u, y - v) > D + 0.000001 for u, v in objects)


def placement_error(x, y, objects, opening=False):
    if x > BAULK or hypot(x - BAULK, y) > ARC:
        return "box"
    return "" if clear(x, y, objects) else "overlap"


def placements(p):
    others = [v for n, v in p.items() if n]
    for i in (7, 10, 9, 8, 6, 5, 4, 3, 2, 1, 0):
        for j in range(41):
            a = pi * (0.5 + j / 40)
            x, y = BAULK + ARC * i / 10 * cos(a), ARC * i / 10 * sin(a)
            if not placement_error(x, y, others):
                yield x, y


def respot(p, n):
    for spot in [n, *range(21, 15, -1)]:
        if clear(*SPOTS[spot], p.values()):
            p[n] = SPOTS[spot]
            return
    start, y = SPOTS[n]
    for direction in [1, -1]:
        x = start
        for a, b in sorted(p.values(), key=lambda t: t[0] * direction):
            if hypot(x - a, y - b) <= D + 0.000002:
                x = a + direction * sqrt((D + 0.000005) ** 2 - (y - b) ** 2)
        if abs(x) <= X - R and clear(x, y, p.values()):
            p[n] = (x, y)
            return
    raise ValueError("無可用置球點")


@dataclass
class Events:
    first: int = 0
    sunk: set = field(default_factory=set)
    simultaneous: set = field(default_factory=set)

    def contact(self, a, b):
        if min(a, b) == 0 and not self.first:
            self.first = max(a, b)


def targets(p, phase):
    return [i for i in p if 0 < i <= 15] if phase == 1 else [phase]


def next_on(p):
    return 1 if any(0 < n <= 15 for n in p) else min(p.keys() - {0}, default=21)


def visible(p, on, origin, full=False, only=None):
    # Test the two extreme tangent paths of the cue-ball centre to each possible ball on.
    x, y = origin
    for n in on:
        u, v = p[n][0] - x, p[n][1] - y
        dist = hypot(u, v)
        if dist <= D + 0.000001:
            return True
        length = dist if full else sqrt(dist * dist - D * D)
        ok = True
        for side in [0] if full else [-1, 1]:
            dx, dy = (length * u - side * D * v) / dist**2, (length * v + side * D * u) / dist**2
            for i, (a, b) in p.items():
                if not i or i == n or (not full and i in on) or (only and i != only):
                    continue
                a -= x
                b -= y
                along = a * dx + b * dy
                if 0 < along < length and abs(a * dy - b * dx) < D - 1e-7:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return True
    return False


@dataclass
class Rack:
    player: int = 1
    phase: int = 1  # 1 red, 0 colour of choice, 16..21 ordered clearance
    opening: bool = True
    hand: bool = True
    free: bool = False
    choice: str = ""
    result: str = "開球"
    winner: int = 0
    points: list = field(default_factory=lambda: [0, 0])
    run: int = 0
    misses: int = 0
    previous: tuple = None

    def options(self, p):
        if self.phase == 0:
            return sorted(n for n in p if n > 15)
        return [0] + ([n for n in sorted(p) if n > 15 and n != self.phase] if self.free else [])

    def decide(self, action, p):
        if action == "restore":
            if self.choice != "miss":
                raise ValueError("不能復位")
            p, self.phase, self.hand, self.opening = self.previous
            self.result = "判定 Miss · 全桌復位重打"
            if self.misses == 2:
                self.result += " · 再失誤判負"
        else:
            self.misses = 0
            self.result = "原位繼續" if action == "accept" else "對手再打"
        if action != "accept":
            self.player = 3 - self.player
            self.free = False
        self.choice = ""
        self.previous = None
        return p

    def remaining(self, p):
        reds = sum(0 < i <= 15 for i in p)
        return reds * 8 + sum(value(i) for i in p if i > 15) + (7 if not self.phase else 0)


def settle(g, p, a, result):
    end, e, _, _ = result
    end = end.copy()
    who = g.player
    phase = g.phase
    on = phase or a["nom"]
    nominated = a["nom"] if g.free else 0
    actual = set(targets(p, on))
    legal = {nominated} if nominated else actual
    prev = {**p, 0: (a["x"], a["y"])}
    hits = e.simultaneous or {e.first}
    # A player must play away from a touching ball. A touching ball on
    # already satisfies the first-contact requirement.
    touching = {
        n for n in prev if n and hypot(prev[n][0] - a["x"], prev[n][1] - a["y"]) <= D + 0.000001
    }
    pushed = {
        i for i in touching if i not in end or hypot(end[i][0] - p[i][0], end[i][1] - p[i][1]) > 0.00001
    }
    if touching & legal and not pushed:
        hits = touching & legal
    wrong = not (hits & legal) or bool(hits - (actual | legal))
    bad = e.sunk - actual - legal - {0}
    foul = bool(pushed) or wrong or 0 in e.sunk or bool(bad)
    potted = e.sunk - {0}
    if (
        nominated
        and not foul
        and not potted
        and len(end) > 3
        and not visible(end, actual, end[0], only=nominated)
    ):
        foul = True
    penalty = max(
        [4, value(on), *[value(i) for i in bad | pushed | ((hits - legal) if wrong else set())]]
    )
    score = 0 if foul else (len(potted) if on == 1 else value(on) * bool(potted))
    last = phase == 21
    before = abs(g.points[0] - g.points[1]) > g.remaining(p)
    g.points[2 - who if foul else who - 1] += penalty if foul else score
    g.run = g.run + score if score else 0
    g.result = (
        ("犯規 · 對手 +" + str(penalty)) if foul else ("進球 +" + str(score) if score else "換手")
    )
    g.previous = (prev, phase, g.hand, g.opening) if foul else None
    g.hand = 0 in e.sunk
    g.free = g.opening = False
    g.player = who if score else 3 - who
    if last and (foul or score):
        if g.points[0] != g.points[1]:
            g.winner = 1 if g.points[0] > g.points[1] else 2
            g.player = g.winner
            return end
        end.pop(0, None)
        end.pop(21, None)
        respot(end, 21)
        g.hand = True
        g.run = 0
        g.player = secrets.choice([1, 2])
        g.choice = "black"
        g.result = "平分 · 重置黑球，抽籤方選先後"
        end[0] = next(placements(end))
        return end
    for n in sorted(potted, reverse=True):
        if n > 15 and (phase in (0, 1) or foul or n == nominated):
            respot(end, n)
    if g.hand:
        end[0] = next(placements(end))
    g.phase = 0 if score and phase == 1 else next_on(end)
    if foul:
        on_next = targets(end, g.phase)
        origins = placements(end) if g.hand else [end[0]]
        g.free = not any(visible(end, on_next, q) for q in origins)
        miss = wrong and (
            g.misses > 0 or (not before and abs(g.points[0] - g.points[1]) <= g.remaining(end))
        )
        g.choice = "miss" if miss else "foul"
        centre = targets(prev, on) if phase else [i for i in prev if i > 15]
        g.misses = g.misses + 1 if miss and visible(prev, centre, prev[0], True) else 0
        if g.misses >= 3:
            g.choice = ""
            g.winner = g.player
            g.result = "警告後第三次未擊中，判負"
    else:
        g.misses = 0
    return end
