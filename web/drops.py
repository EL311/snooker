"""Pocket jaws, unsupported-edge descent and damped contact with the catcher."""

from math import hypot, copysign, sqrt
from rules import X, Y, R

SNOOKER = R < 0.022
K = 2.54 / 3.569 if SNOOKER else 1.0
JAW = (0.092 if SNOOKER else 0.10795) * K / sqrt(2)
SIDE = (0.099 if SNOOKER else 0.12065) * K / 2


def pocket(b):
    """Return hole centre only after the centre of mass passes the slate edge."""
    x, y, vx, vy = b[:4]
    sx, sy = copysign(1, x), copysign(1, y)
    corner = abs(x) > X - JAW and abs(y) > Y - JAW
    if not corner and not (abs(x) < SIDE and abs(y) > Y - R):
        return None
    cx, cy = (sx * (X + 0.025 * K), sy * (Y + 0.025 * K)) if corner else (0, sy * (Y + 0.064 * K))
    # Rounded noses can reject shallow cuts or change the entry angle.
    jaws = (
        [(sx * (X - JAW), sy * Y), (sx * X, sy * (Y - JAW))]
        if corner
        else [(-SIDE, sy * Y), (SIDE, sy * Y)]
    )
    for u, v in jaws:
        dx, dy = x - u, y - v
        d = hypot(dx, dy)
        if 0 < d < R:
            nx, ny = dx / d, dy / d
            impact = vx * nx + vy * ny
            if impact < 0:
                b[0] += nx * (R - d)
                b[1] += ny * (R - d)
                b[2] -= 1.67 * impact * nx
                b[3] -= 1.67 * impact * ny
                return "jaw"
    if hypot(x - cx, y - cy) < 0.058 * K:
        return (cx, cy)
    # An oblique shot that misses the opening meets the far facing.
    if abs(x) > X + 0.012 * K or abs(y) > Y + 0.022 * K:
        return "face"
    return "mouth"


def descend(b, hole, index, rate):
    """Integrate in SI units. Samples carry height relative to rolling centre."""
    cx, cy = hole
    x, y = (b[0] - cx) / K, (b[1] - cy) / K
    vx, vy = b[2] / K, b[3] / K
    radius = R / K
    z = vz = 0.0
    dt = 1 / (rate * 16)
    direction = -1 if cx > 0 else 1
    stop = max(0, 0.815 - index * 0.053) if SNOOKER else 0
    slide = speed = 0.0
    # Alternate sides of a narrow boot so ten balls fit below the bed.
    if SNOOKER:
        bottom = 0.345 - max(0, index - 15) * 0.053
    else:
        bottom = 0.38 - index * 0.030
        slot = 0.025 if index % 2 else -0.025
    samples = []
    settled = False
    for i in range(rate * 16 * 4):
        if not settled:
            vz -= 9.81 * dt
            z += vz * dt
            x += vx * dt
            y += vy * dt
            # Sphere clears the inner edge progressively, then meets liner/net.
            rim = sqrt(max(0, radius**2 - max(0, z + radius) ** 2))
            width = 0.058 - rim
            if SNOOKER:
                width -= 0.024 * max(0, min(1, (-z - 0.13) / 0.205))
            dist = hypot(x, y)
            if dist > width:
                nx, ny = x / dist, y / dist
                x, y = width * nx, width * ny
                j = max(0, nx * vx + ny * vy) * 1.21
                vx -= nx * j
                vy -= ny * j
            if not SNOOKER and -z > bottom - 0.065:
                # Guide into the gap between the previous ball and the wall.
                w = min(1, dt * 50)
                x += (slot - x) * w
                y *= 1 - w
            if z <= -bottom:
                if not SNOOKER:
                    x, y = slot, 0.0
                z = -bottom
                vz = abs(vz) * (0.21 if SNOOKER else 0.14)
                vx *= 0.45
                vy *= 0.45
                if vz < 0.09:
                    settled = True
                    speed = 0.23 if stop else 0
        elif SNOOKER:
            # Roll along the sloping pair of rails until the previous ball or stop.
            x *= 0.97
            y *= 0.97
            speed += (9.81 * 0.115 * 5 / 7 - 0.18 - 0.45 * speed) * dt
            slide += speed * dt
            if slide >= stop:
                slide = stop
                speed *= -0.12
                if abs(speed) < 0.04:
                    speed = 0
            z = -bottom - 0.115 * slide
        if i % 16 == 15:
            samples.append(
                [round(cx + (x + direction * slide) * K, 5), round(cy + y * K, 5), round(z * K, 5)]
            )
            if settled and (not SNOOKER or (speed == 0 and slide == stop)):
                break
    return samples


def add_tracks(frames, entries, held, rate):
    counts = {}
    for x, y, z in held.values():
        if not SNOOKER:
            key = (0 if abs(x) < 0.1 else copysign(1, x), copysign(1, y))
            counts[key] = counts.get(key, 0) + 1
        else:
            key = (0 if abs(x) < 0.85 * K else copysign(1, x), copysign(1, y))
            counts[key] = counts.get(key, 0) + 1
    for n, start, b, hole in entries:
        key = (0 if not hole[0] else copysign(1, hole[0]), copysign(1, hole[1]))
        samples = descend(b, hole, counts.get(key, 0), rate)
        counts[key] = counts.get(key, 0) + 1
        while len(frames) < start + len(samples) + 6:
            frames.append(frames[-1].copy())
        for i in range(start, len(frames)):
            frames[i][n] = samples[min(i - start, len(samples) - 1)]
