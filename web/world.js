import * as T from "./vendor/three.module.min.js";
const Z = (0.815 * 2.54) / 3.569,
  R = (0.02625 * 2.54) / 3.569,
  TAU = Math.PI * 2;
const V = (...p) => new T.Vector3(...p),
  clamp = T.MathUtils.clamp;
export async function create(canvas, click) {
  const response = await fetch("/table.json.gz");
  if (!response.ok) throw Error("Missing table");
  const [materials, models] = await response.json();
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(38, 1, 0.018, 55);
  camera.up.set(0, 0, 1);
  scene.background = new T.Color(0x1f1721);
  scene.fog = new T.FogExp2(0x162030, 0.052);
  const light = new T.DirectionalLight(0xfffcf3, 2.15);
  light.position.set(-2, -3, 6);
  const rim = new T.DirectionalLight(0xd9f4ff, 1.2);
  rim.position.set(3, 4, 3);
  scene.add(light, rim, new T.HemisphereLight(0xeaf5ff, 0x8196ac, 1.6));
  // Subtle woven surface and contact darkening near the cushion noses.
  const fabric = document.createElement("canvas");
  fabric.width = 1536;
  fabric.height = 768;
  const fc = fabric.getContext("2d"),
    pixels = fc.createImageData(1536, 768);
  for (let y = 0; y < 768; y++)
    for (let x = 0; x < 1536; x++) {
      const a = Math.abs(x - 768) / 768,
        b = Math.abs(y - 384) / 384;
      const edge = Math.min((1 - a) * 768, (1 - b) * 384);
      const level =
        254 - 24 * (a * a + b * b) - 54 * Math.exp(-Math.max(0, edge - 27) / 7) + Math.random() * 9;
      const o = (y * 1536 + x) * 4;
      pixels.data[o] = pixels.data[o + 1] = pixels.data[o + 2] = level;
      pixels.data[o + 3] = 255;
    }
  fc.putImageData(pixels, 0, 0);
  const felt = new T.CanvasTexture(fabric);
  const wood = document.createElement("canvas");
  wood.width = 1024;
  wood.height = 256;
  const wc = wood.getContext("2d"),
    grain = wc.createImageData(1024, 256);
  for (let y = 0; y < 256; y++)
    for (let x = 0; x < 1024; x++) {
      const w = y + 3 * Math.sin(x * 0.012 + y * 0.047) + Math.sin(x * 0.024 + y * 0.09);
      const v = 209 + 18 * Math.cos(w * 0.27) + 11 * Math.sin(w * 1.7) + 12 * Math.random();
      const i = (y * 1024 + x) * 4;
      grain.data[i] = v;
      grain.data[i + 1] = v - 17;
      grain.data[i + 2] = v - 23;
      grain.data[i + 3] = 255;
    }
  wc.putImageData(grain, 0, 0);
  const timber = new T.CanvasTexture(wood);
  timber.wrapS = timber.wrapT = T.RepeatWrapping;
  const groups = {};
  for (const [key, parts] of Object.entries(models)) {
    const group = (groups[key] = new T.Group());
    for (const [name, [points, normals, indices]] of Object.entries(parts)) {
      const geometry = new T.BufferGeometry();
      geometry.setAttribute(
        "position",
        new T.Float32BufferAttribute(
          points.map((n) => n / 1e6),
          3,
        ),
      );
      geometry.setAttribute(
        "normal",
        new T.Float32BufferAttribute(
          normals.map((n) => n / 1e4),
          3,
        ),
      );
      geometry.setIndex(indices);
      const shiny = name.startsWith("Ball") || name === "Ivory";
      const color = new T.Color(...materials[name]);
      const mat = new T.MeshPhongMaterial({
        color,
        side: T.DoubleSide,
        specular: shiny ? 0x989898 : 0x242424,
        shininess: shiny ? 85 : 30,
      });
      if (name === "Felt" || name === "RailFelt") {
        mat.color.set(name === "Felt" ? 0x08703b : 0x08542f);
        mat.specular.set(0x050808);
      }
      if (name === "Felt") {
        const uv = new Float32Array((points.length / 3) * 2);
        for (let i = 0; i < points.length / 3; i++) {
          uv[2 * i] = 0.5 + points[i * 3] / 2640000;
          uv[2 * i + 1] = 0.5 + points[i * 3 + 1] / 1370000;
        }
        geometry.setAttribute("uv", new T.BufferAttribute(uv, 2));
        mat.map = felt;
      }
      if (["Rose", "Cherry", "Walnut"].includes(name)) {
        mat.map = timber;
        mat.shininess = 45;
        mat.color.multiplyScalar(1.55);
        const uv = [];
        for (let i = 0; i < points.length; i += 3)
          uv.push(
            (points[i] + points[i + 1]) * 0.0000015,
            (points[i + 2] + 0.4 * points[i + 1]) * 0.000008,
          );
        geometry.setAttribute("uv", new T.Float32BufferAttribute(uv, 2));
      }
      if (name === "Mark") {
        mat.polygonOffset = true;
        mat.polygonOffsetFactor = -2;
        mat.polygonOffsetUnits = -2;
      }
      group.add(new T.Mesh(geometry, mat));
    }
    scene.add(group);
  }
  const ground = new T.Mesh(new T.PlaneGeometry(50, 50), new T.MeshBasicMaterial({ color: 0x44333b }));
  scene.add(ground);
  const bounce = new T.PointLight(0xffab77, 1.4, 3.5);
  bounce.position.set(0, -1.4, 0.32);
  scene.add(bounce);
  const tex = document.createElement("canvas");
  tex.width = tex.height = 96;
  const g = tex.getContext("2d"),
    fade = g.createRadialGradient(48, 48, 0, 48, 48, 48);
  fade.addColorStop(0, "#000e");
  fade.addColorStop(0.5, "#0006");
  fade.addColorStop(1, "#0000");
  g.fillStyle = fade;
  g.fillRect(0, 0, 96, 96);
  const shade = new T.MeshBasicMaterial({
    map: new T.CanvasTexture(tex),
    transparent: true,
    depthWrite: false,
  });
  function shadow(w, h, z) {
    const mesh = new T.Mesh(new T.PlaneGeometry(w, h), shade);
    mesh.position.z = z;
    scene.add(mesh);
    return mesh;
  }
  shadow(4.8, 2.9, 0.002);
  for (const x of [-1.46, -0.52, 0.52, 1.46])
    for (const y of [-0.705, 0.705]) {
      const foot = shadow(0.37, 0.32, 0.003);
      foot.position.x = (x * 2.54) / 3.569;
      foot.position.y = (y * 2.54) / 3.569;
    }
  const palette = [
    0xfffefa,
    ...Array(15).fill(0xe01f28),
    0xfbc622,
    0x119447,
    0x844422,
    0x1761e0,
    0xff839f,
    0x17131f,
  ];
  const geo = new T.SphereGeometry(R, 40, 28);
  const balls = palette.map((color) => {
    const model = new T.Mesh(geo, new T.MeshPhongMaterial({ color, shininess: 95, specular: 0x999999 }));
    scene.add(model);
    return { model, shadow: shadow(0.06, 0.06, Z + 0.0003) };
  });
  const bx = -1.27 + (0.737 * 2.54) / 3.569,
    rad = (0.292 * 2.54) / 3.569;
  const box = new T.Mesh(
    new T.CircleGeometry(rad, 80, Math.PI / 2, Math.PI),
    new T.MeshBasicMaterial({ color: 0xfffa76, transparent: true, opacity: 0.35 }),
  );
  box.position.set(bx, 0, Z + 0.001);
  scene.add(box);
  let marks = [V(bx, -0.635, Z + 0.0006), V(bx, 0.635, Z + 0.0006), V(bx, rad, Z + 0.0006)];
  for (let i = 0; i <= 64; i++) {
    let a = Math.PI * (0.5 + i / 64);
    marks.push(V(bx + rad * Math.cos(a), rad * Math.sin(a), Z + 0.0006));
  }
  scene.add(
    new T.Line(
      new T.BufferGeometry().setFromPoints(marks),
      new T.LineBasicMaterial({ color: 0xafd4be }),
    ),
  );
  groups.Cue.scale.setScalar(2.54 / 3.569);
  const pathGroup = new T.Group();
  scene.add(pathGroup);
  const pathMaterials = [0x76faff, 0xffcd4d].map(
    (color) => new T.MeshBasicMaterial({ color, side: T.DoubleSide }),
  );
  let oldPaths;
  function paths(lines) {
    if (oldPaths === lines) return;
    oldPaths = lines;
    for (const o of pathGroup.children) o.geometry.dispose();
    pathGroup.clear();
    for (const [id, points] of Object.entries(lines)) {
      if (points.length < 2) continue;
      const positions = [],
        height = Z + 0.002;
      for (let i = 1; i < points.length; i++) {
        const [x, y] = points[i - 1],
          [u, v] = points[i],
          l = Math.hypot(u - x, v - y);
        if (!l) continue;
        const a = ((v - y) * 0.0028) / l,
          b = ((x - u) * 0.0028) / l;
        positions.push(
          x + a,
          y + b,
          height,
          x - a,
          y - b,
          height,
          u + a,
          v + b,
          height,
          u + a,
          v + b,
          height,
          x - a,
          y - b,
          height,
          u - a,
          v - b,
          height,
        );
      }
      const geom = new T.BufferGeometry();
      geom.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
      const mat = pathMaterials[+id === 0 ? 0 : 1];
      const ring = new T.Mesh(new T.RingGeometry(R - 0.002, R + 0.002, 40), mat);
      ring.position.set(...points.at(-1), height);
      pathGroup.add(new T.Mesh(geom, mat), ring);
    }
  }
  const pivot = V(0, 0, Z),
    ray = new T.Raycaster(),
    plane = new T.Plane(V(0, 0, 1), -Z - R);
  let yaw = 0,
    pitch = 0,
    distance = 0,
    linked = false,
    cur,
    oldPosition;
  function align(a) {
    if (!Number.isFinite(a?.angle)) return;
    yaw = (a.angle * Math.PI) / 180;
    pivot.set(a.x + 0.25 * Math.cos(yaw), a.y + 0.25 * Math.sin(yaw), Z + R);
  }
  function render() {
    if (!canvas.clientWidth) return;
    const r = distance * Math.cos(pitch);
    camera.position
      .copy(pivot)
      .add(V(-Math.cos(yaw) * r, -Math.sin(yaw) * r, distance * Math.sin(pitch)));
    camera.lookAt(pivot);
    renderer.render(scene, camera);
  }
  function resize() {
    if (!canvas.clientWidth) return;
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    camera.aspect = canvas.clientWidth / canvas.clientHeight;
    camera.updateProjectionMatrix();
    render();
  }
  new ResizeObserver(resize).observe(canvas);
  function preset(mode, a, pocket) {
    linked = mode === "cue";
    if (mode === "pocket") {
      const [i, j] = pocket;
      yaw = Math.atan2(-j, -i * 0.64);
      distance = 0.78;
      pitch = 0.145;
      pivot.set(i * 1.2, j * 0.663, Z - 0.135);
    } else if (linked) {
      align(a);
      distance = 1.23;
      pitch = 0.235;
    } else {
      yaw = 1.12;
      pitch = 0.59;
      distance = 3.6;
      pivot.set(0, 0, 0.23);
    }
    resize();
  }
  function update({ held, balls: positions, aim, back, moving, cue, lines, box: showBox }) {
    positions = { ...held, ...positions };
    cur = aim;
    box.visible = showBox;
    if (linked && !moving) align(aim);
    for (let n = 0; n < 22; n++) {
      const { model, shadow } = balls[n],
        p = positions[n],
        old = oldPosition?.[n];
      shadow.visible = model.visible = !!p;
      if (!p) continue;
      model.position.set(p[0], p[1], Z + R + (p[2] || 0));
      shadow.visible = !p[2];
      shadow.position.set(p[0] + 0.004, p[1] + 0.004, Z + 0.00035);
      if (moving && p.length === 7) {
        model.quaternion.set(p[3], p[4], p[5], p[6]).normalize();
      } else if (moving && old) {
        const dx = p[0] - old[0],
          dy = p[1] - old[1],
          d = Math.hypot(dx, dy);
        if (d > 1e-7) model.rotateOnWorldAxis(V(-dy / d, dx / d, 0), d / R);
      } else model.quaternion.identity();
    }
    oldPosition = positions;
    const stick = groups.Cue;
    stick.visible = cue;
    if (cue) {
      const t = (aim.angle * Math.PI) / 180,
        s = (aim.side * 0.001 * 2.54) / 3.569,
        h = (aim.high * 0.001 * 2.54) / 3.569;
      const dx = Math.cos(t),
        dy = Math.sin(t);
      const x = aim.x + dy * s,
        y = aim.y - dx * s;
      const offset = Math.sqrt(R * R - s * s - h * h) + 0.016 + back * 0.0004;
      // Clearance envelope includes the outer radius of the butt and the rail cap.
      // Measure from the ball, even when the withdrawn tip is already over the rail.
      let slope = 0.046;
      for (const [v, d, edge] of [
        [x, dx, 1.27],
        [y, dy, (0.889 * 2.54) / 3.569],
      ]) {
        if (Math.abs(d) < 1e-8) continue;
        const distance = Math.max(0, (edge + Math.sign(d) * v - 0.018) / Math.abs(d));
        if (distance < 1.6) slope = Math.max(slope, (0.066 - R - h) / Math.max(distance, 0.055));
      }
      let z = Z + R + h + offset * slope;
      const tx = x - dx * offset,
        ty = y - dy * offset;
      for (const [v, d, edge] of [
        [tx, dx, 1.27],
        [ty, dy, (0.889 * 2.54) / 3.569],
      ]) {
        if (Math.abs(v) >= edge - 0.018) z = Math.max(z, Z + 0.066);
        else if (Math.abs(d) > 1e-8)
          z = Math.max(z, Z + 0.066 - (slope * (edge + Math.sign(d) * v - 0.018)) / Math.abs(d));
      }
      stick.position.set(tx, ty, z);
      stick.rotation.set(0, Math.atan(slope), t, "ZYX");
    }
    paths(lines);
    render();
  }
  function pick(e) {
    const b = canvas.getBoundingClientRect();
    ray.setFromCamera(
      { x: (2 * (e.clientX - b.left)) / b.width - 1, y: 1 - (2 * (e.clientY - b.top)) / b.height },
      camera,
    );
    return ray.ray.intersectPlane(plane, V());
  }
  function pan(dx, dy) {
    const scale = (distance * 0.7) / canvas.clientHeight;
    pivot.x += (-dx * Math.sin(yaw) + dy * Math.cos(yaw)) * scale;
    pivot.y += (dx * Math.cos(yaw) + dy * Math.sin(yaw)) * scale;
    pivot.x = clamp(pivot.x, -3, 3);
    pivot.y = clamp(pivot.y, -2, 2);
  }
  function zoom(f) {
    distance = clamp(distance * f, 0.13, 7.8);
  }
  const pointers = new Map();
  let travel = 0,
    clickTimer;
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, e);
    travel = pointers.size > 1 ? 99 : 0;
  };
  canvas.onpointermove = (e) => {
    const old = pointers.get(e.pointerId);
    if (!old) return;
    const dx = e.clientX - old.clientX,
      dy = e.clientY - old.clientY;
    pointers.set(e.pointerId, e);
    travel += Math.hypot(dx, dy);
    if (travel < 4) return;
    linked = false;
    if (pointers.size === 2) {
      const other = [...pointers.values()].find((p) => p !== e);
      const dist = (p) => Math.max(1, Math.hypot(p.clientX - other.clientX, p.clientY - other.clientY));
      zoom(dist(old) / dist(e));
      pan(dx * 0.5, dy * 0.5);
    } else if (e.buttons !== 1 || e.shiftKey) pan(dx, dy);
    else {
      yaw -= dx * 0.007;
      pitch = clamp(pitch + dy * 0.006, 0.035, 1.568);
    }
    render();
  };
  canvas.onpointerup = (e) => {
    if (travel < 4 && e.button === 0) {
      const pos = pick(e);
      if (pos) {
        clearTimeout(clickTimer);
        clickTimer = setTimeout(() => click(pos.x, pos.y), 220);
      }
    }
    pointers.delete(e.pointerId);
  };
  canvas.onlostpointercapture = (e) => pointers.delete(e.pointerId);
  canvas.ondblclick = (e) => {
    clearTimeout(clickTimer);
    const pos = pick(e);
    if (pos) {
      linked = false;
      pivot.copy(pos);
      render();
    }
  };
  canvas.onwheel = (e) => {
    e.preventDefault();
    zoom(Math.exp(clamp(e.deltaY, -250, 250) * 0.0016));
    render();
  };
  function key(e) {
    const k = e.key.toLowerCase();
    if (!["w", "a", "s", "d", "q", "e"].includes(k)) return false;
    linked = false;
    pan(k === "a" ? 28 : k === "d" ? -28 : 0, k === "w" ? 28 : k === "s" ? -28 : 0);
    pivot.z = clamp(pivot.z + (k === "e" ? 0.045 : k === "q" ? -0.045 : 0), 0.03, 2.5);
    render();
    return true;
  }
  return { preset, update, key };
}
