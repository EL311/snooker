"""Export visible USD geometry to a gzipped, indexed browser mesh bundle."""

import gzip
import json
from pathlib import Path

import numpy as np
from pxr import Usd, UsdGeom, UsdShade

ROOT = Path(__file__).resolve().parents[1]
stage = Usd.Stage.Open(str(ROOT / "Snooker.usd"))
cache = UsdGeom.XformCache()
materials = {}
models = {}
for prim in stage.Traverse():
    if not prim.IsA(UsdGeom.Mesh):
        continue
    mesh = UsdGeom.Mesh(prim)
    if mesh.ComputeVisibility() == "invisible":
        continue
    parts = str(prim.GetPath()).split("/")
    key = parts[3] if parts[2] == "Balls" else parts[2]
    if key not in ("Table","Cue") or prim.GetName()=="BreakMarks":
        continue
    group = models.setdefault(key, {})
    root = stage.GetPrimAtPath("/World/" + ("Balls/" if parts[2] == "Balls" else "") + key)
    transform = np.asarray(cache.ComputeRelativeTransform(prim, root)[0])
    p = np.asarray(mesh.GetPointsAttr().Get()) @ transform[:3, :3] + transform[3, :3]
    if key=="Table": p=p*(2.54/3.569)
    material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0].GetPrim()
    shader = material.GetChild("Surface")
    name = material.GetName()
    materials[name] = list(shader.GetAttribute("inputs:diffuseColor").Get())
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    offset = counts.cumsum() - counts
    triangles = np.concatenate(
        [
            np.stack([indices[o], indices[o + k - 1], indices[o + k]], axis=1)
            for k in range(2, max(counts))
            if len(o := offset[counts > k])
        ]
    )
    normals = mesh.GetNormalsAttr().Get()
    if normals is None:
        p = p[triangles.flatten()]
        triangles = np.arange(len(p)).reshape(-1, 3)
        n = np.cross(p[1::3] - p[::3], p[2::3] - p[::3]).repeat(3, 0)
    else:
        n = np.asarray(normals) @ np.linalg.inv(transform[:3, :3]).T
    n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-12)
    points, norms, faces = group.setdefault(name, ([], [], []))
    faces.extend((triangles + len(points) // 3).flatten().tolist())
    points.extend(np.rint(p * 1e6).astype(int).flatten().tolist())
    norms.extend(np.rint(n * 1e4).astype(int).flatten().tolist())

raw = json.dumps([materials, models], separators=(",", ":")).encode()
(ROOT / "web/table.json.gz").write_bytes(gzip.compress(raw, 6, mtime=0))
