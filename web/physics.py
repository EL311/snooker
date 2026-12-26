"""Planar sphere model. Distances are metres scaled by K, spin uses surface speed R*omega."""

import math
from rules import Events, K, R, X, Y

D = 2 * R
A, B = X - R, Y - R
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


def rail(b, axis):
    other = 1 - axis
    sign = math.copysign(1, b[axis])
    b[axis] = sign * (A if axis == 0 else B)
    v = b[axis + 2] * sign
    if v <= 0:
        return False
    sign *= 1 if axis == 0 else -1
    kick = max(-0.37 * v, min(0.37 * v, -(b[other + 2] + sign * b[6]) / 3.5))
    b[axis + 2] *= -0.85
    b[other + 2] += kick
    b[6] += 2.5 * sign * kick
    b[other + 4] *= 0.46
    return True


from drops import pocket, add_tracks


def simulate(positions, aim, held=None):
    entries = []
    bodies = {i: [*p, 0.0, 0.0, 0.0, 0.0, 0.0] for i, p in positions.items()}
    angle = math.radians(aim["angle"])
    dx, dy = math.cos(angle), math.sin(angle)
    sx, sy = aim["side"] * 0.001 * K / R, aim["high"] * 0.001 * K / R
    speed = K * 1.73 * aim["speed"] / (1 + 0.142 / 0.54 + 2.5 * (sx * sx + sy * sy))
    bodies[0] = [
        aim["x"],
        aim["y"],
        dx * speed,
        dy * speed,
        -dy * sy * 2.5 * speed,
        dx * sy * 2.5 * speed,
        sx * 2.5 * speed,
    ]
    events = Events()
    frames = []
    paths = {i: [b[:2]] for i, b in bodies.items()}

    def mark(n):
        b = bodies[n]
        if b[:2] != paths[n][-1]:
            paths[n].append(b[:2])

    def frame():
        frames.append({n: [round(v, 5) for v in b[:2]] for n, b in bodies.items()})

    frame()
    for tick in range(18 * RATE):
        peak = max((math.hypot(b[2], b[3]) for b in bodies.values()), default=0)
        if peak == 0:
            break
        steps = max(4, math.ceil(peak / (0.006 * RATE)))
        dt = 1 / (RATE * steps)
        for _ in range(steps):
            for n, b in list(bodies.items()):
                x, y, vx, vy, wx, wy, wz = b
                if vx == vy == wx == wy == 0:
                    continue
                # Coulomb friction at the contact patch, transitioning to rolling.
                u, v = vx - wy, vy + wx
                f = min(1 / 3.5, K * 1.962 * dt / max(1e-12, math.hypot(u, v)))
                vx -= f * u
                vy -= f * v
                wx -= 2.5 * f * v
                wy += 2.5 * f * u
                drag = 1 - 0.68 * dt
                if math.hypot(vx, vy) < 0.052 and math.hypot(wx, wy) < 0.055:
                    vx = vy = wx = wy = 0.0
                x += vx * dt
                y += vy * dt
                b[:] = x, y, vx, vy, wx * drag, wy * drag, wz * drag
                if abs(x) > A or abs(y) > B:
                    hole = pocket(b)
                    if isinstance(hole, tuple):
                        mark(n)
                        entries.append((n, len(frames), b, hole))
                        paths[n].append(hole)
                        events.sunk.add(n)
                        del bodies[n]
                        continue
                    if hole in ("mouth", "jaw"):
                        if hole == "jaw":
                            mark(n)
                            events.contact(n, -1)
                        continue
                    for axis, limit in enumerate((A, B)):
                        if abs(b[axis]) > limit and rail(b, axis):
                            mark(n)
                            events.contact(n, -1)
            items = list(bodies.items())
            initial = not events.first
            for j, (n, b) in enumerate(items):
                for m, c in items[j + 1 :]:
                    dx = c[0] - b[0]
                    if abs(dx) >= D:
                        continue
                    dy = c[1] - b[1]
                    if abs(dy) >= D:
                        continue
                    dist = math.hypot(dx, dy)
                    if not 0 < dist < D:
                        continue
                    nx, ny = dx / dist, dy / dist
                    overlap = (D - dist) * 0.5
                    b[0] -= nx * overlap
                    b[1] -= ny * overlap
                    c[0] += nx * overlap
                    c[1] += ny * overlap
                    ux, uy = b[2] - c[2], b[3] - c[3]
                    impulse = 0.975 * (ux * nx + uy * ny)
                    if impulse <= 0:
                        continue
                    if initial and min(n, m) == 0:
                        events.simultaneous.add(max(n, m))
                    events.contact(n, m)
                    mark(n)
                    mark(m)
                    # Tangential impulse couples sidespin and collision throw.
                    slip = uy * nx - ux * ny + b[6] + c[6]
                    friction = max(-0.05 * impulse, min(0.05 * impulse, slip / 7))
                    ix, iy = impulse * nx - friction * ny, impulse * ny + friction * nx
                    b[2] -= ix
                    b[3] -= iy
                    c[2] += ix
                    c[3] += iy
                    b[6] -= 2.5 * friction
                    c[6] -= 2.5 * friction
        frame()
        for n, b in bodies.items():
            px, py = paths[n][-1]
            if (b[0] - px) ** 2 + (b[1] - py) ** 2 > 0.035**2:
                mark(n)
    for n in bodies:
        mark(n)
    lines = {n: [[round(x, 5), round(y, 5)] for x, y in paths[n]] for n in {0, events.first}}
    add_tracks(frames, entries, held or {}, RATE)
    return {i: tuple(b[:2]) for i, b in bodies.items()}, events, frames, lines
