"""Runs only on the Kit main thread. Never save edits to the source USD."""

import json
import math
import os
import traceback
from pathlib import Path
import omni.physx
import omni.kit.app
from pxr import Gf, PhysicsSchemaTools, PhysxSchema, Usd, UsdUtils

ROOT = Path(os.environ["BILLIARD_ROOT"])
SNOOKER = (ROOT / "Snooker.usd").exists()
USD = ROOT / ("Snooker.usd" if SNOOKER else "NineBall.usd")
K = 2.54 / 3.569 if SNOOKER else 1.0
HZ = 240
FPS = 30


class Billiards:
    def __init__(self):
        self.sim = omni.physx.get_physx_simulation_interface()
        self.phys = omni.physx.get_physx_interface()
        self.stage = s = Usd.Stage.Open(str(USD))
        s.SetEditTarget(s.GetSessionLayer())
        cue = s.GetPrimAtPath("/World/Cue")
        self.cue_mass = cue.GetAttribute("physics:mass").Get()
        leather = s.GetPrimAtPath("/World/PhysicsMaterials/Leather")
        self.tip_restitution = leather.GetAttribute("physics:restitution").Get()
        cue.SetActive(False)
        self.balls = {
            o.GetAttribute("pool:number").Get(): o
            for o in s.GetPrimAtPath("/World/Balls").GetChildren()
        }
        white = self.balls[0]
        self.z = white.GetAttribute("xformOp:translate").Get()[2]
        self.r = s.GetPrimAtPath("/World/Balls/CueBall/Collision").GetAttribute("radius").Get()
        self.mass = white.GetAttribute("physics:mass").Get()
        self.actors = {}
        for n, obj in self.balls.items():
            PhysxSchema.PhysxContactReportAPI.Apply(obj).CreateThresholdAttr(0.0)
            self.actors[PhysicsSchemaTools.sdfPathToInt(obj.GetPath())] = n
            obj.GetAttribute("physxRigidBody:linearDamping").Set(0.16)
        for obj in s.Traverse():
            path = str(obj.GetPath())
            if "/Cushions/" in path or path.endswith("/Facing"):
                self.actors[PhysicsSchemaTools.sdfPathToInt(obj.GetPath())] = -1
        if len(self.balls) != (22 if SNOOKER else 10):
            raise RuntimeError("Unexpected USD ball count")
        self.stage_id = UsdUtils.StageCache.Get().Insert(s).ToLongInt()
        self.sub = self.sim.subscribe_contact_report_events(self.contact)

    def contact(self, headers, data):
        for h in headers:
            a, b = self.actors.get(h.actor0), self.actors.get(h.actor1)
            if a is None or b is None or not h.num_contact_data:
                continue
            if a in self.removed or b in self.removed:
                continue
            pair = tuple(sorted((a, b)))
            if pair in self.hits:
                continue
            if any(
                sum(v * v for v in data[i].impulse) > 1e-12
                for i in range(h.contact_data_offset, h.contact_data_offset + h.num_contact_data)
            ):
                # A bank before first object contact must not suppress a later rail.
                if pair[0] == 0 and not self.first_hit:
                    self.hits.discard((-1, 0))
                    self.first_hit = True
                self.hits.add(pair)
                self.contacts.append((self.tick, a, b))

    def run(self, positions, aim, held):
        # A fresh PhysX scene per preview prevents carry-over of sleep and contact state.
        self.hits = set()
        self.first_hit = False
        self.contacts = []
        self.removed = set(map(int, held))
        active = {int(n): p for n, p in {**held, **positions}.items()}
        active[0] = [aim["x"], aim["y"]]
        paths = {}
        for n, obj in self.balls.items():
            if obj.IsActive() != (n in active):
                obj.SetActive(n in active)
            if n not in active:
                continue
            paths[n] = str(obj.GetPath())
            x, y, *dz = active[n]
            obj.GetAttribute("xformOp:translate").Set(
                Gf.Vec3d(x / K, y / K, self.z + (dz[0] / K if dz else 0))
            )
        angle = math.radians(aim["angle"])
        dx, dy = math.cos(angle), math.sin(angle)
        side, high = [aim[k] * 0.001 / self.r for k in ("side", "high")]
        # A single cue impulse sets initial velocity and spin. PhysX handles all later contacts.
        speed = (
            (1 + self.tip_restitution)
            * aim["speed"]
            / (1 + self.mass / self.cue_mass + 2.5 * (side**2 + high**2))
        )
        omega = math.degrees(2.5 * speed / self.r)
        white = self.balls[0]
        white.GetAttribute("physics:velocity").Set(Gf.Vec3f(speed * dx, speed * dy, 0))
        white.GetAttribute("physics:angularVelocity").Set(
            Gf.Vec3f(-dy * high * omega, dx * high * omega, side * omega)
        )
        if not self.sim.attach_stage(self.stage_id):
            raise RuntimeError("PhysX attach_stage failed")
        try:
            return self.integrate(paths, active)
        finally:
            self.sim.detach_stage()

    def integrate(self, paths, active):
        frames = [{n: [*p[:2], p[2] if len(p) > 2 else 0, 0, 0, 0, 1] for n, p in active.items()}]
        sunk, off, crossed = set(), set(), set()
        still = 0
        # Read back rigid poses at playback cadence, with eight fixed steps per frame.
        for j in range(18 * FPS):
            for k in range(HZ // FPS):
                self.tick = j * (HZ // FPS) + k
                self.sim.simulate(1 / HZ, self.tick / HZ)
                self.sim.fetch_results()
            frame = {}
            moving = False
            for n, path in paths.items():
                pose = self.phys.get_rigidbody_transformation(path)
                if not pose["ret_val"]:
                    raise RuntimeError("missing PhysX body " + path)
                x, y, z = pose["position"]
                dz = z - self.z
                if n not in self.removed:
                    if n and x < -0.635:
                        crossed.add(n)
                    if abs(x) > 1.27 / K + 0.15 or abs(y) > 0.635 / K + 0.15:
                        off.add(n)
                        self.removed.add(n)
                    elif dz < -0.058:
                        sunk.add(n)
                        self.removed.add(n)
                if n in off or dz < -1:
                    continue
                p = [round(x * K, 6), round(y * K, 6)]
                if abs(dz) > 0.0001 or n in self.removed:
                    p.append(round(dz * K, 6))
                if len(p) == 2:
                    p.append(0)
                # Match quaternion hemispheres for continuous browser interpolation.
                q = list(pose["rotation"])
                prior = frames[-1].get(n)
                if prior and sum(a * b for a, b in zip(q, prior[3:])) < 0:
                    q = [-v for v in q]
                p.extend(round(v, 5) for v in q)
                frame[n] = p
                old = frames[-1].get(n, p)
                if math.dist(p[:2], old[:2]) > 0.00025 * K or abs(p[2] - old[2]) > 0.00025 * K:
                    moving = True
            frames.append(frame)
            still = 0 if moving else still + 1
            if still >= 5:
                break
        return dict(
            frames=frames,
            end={n: p[:2] for n, p in frame.items() if n not in self.removed},
            contacts=self.contacts,
            crossed=list(crossed),
            off=list(off),
            sunk=list(sunk),
        )


def send(data):
    stream.write(json.dumps(data, allow_nan=False, separators=(",", ":")).encode() + b"\n")
    stream.flush()


try:
    fd = int(os.environ["BILLIARD_FD"])
    with os.fdopen(fd, "rb") as incoming, os.fdopen(os.dup(fd), "wb") as stream:
        try:
            engine = Billiards()
            send(dict(ready=f"PhysX ready · {USD.name} · {len(engine.balls)} bodies · {HZ} Hz"))
            for line in incoming:
                send(engine.run(*json.loads(line)))
        except Exception as exc:
            traceback.print_exc()
            send(dict(error=str(exc)))
finally:
    omni.kit.app.get_app().post_quit()
