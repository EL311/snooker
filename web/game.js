"use strict";
const $ = (id) => document.getElementById(id),
  board = $("board"),
  ctx = board.getContext("2d");
const colors = [
  "#fff",
  ...Array(15).fill("#e41c2b"),
  "#f9d122",
  "#0b953e",
  "#884129",
  "#124cee",
  "#ff85a7",
  "#171320",
];
const K = 2.54 / 3.569,
  bx = -1.27 + 0.737 * K,
  arc = 0.292 * K;
function nameOf(n) {
  return n === 0
    ? "不使用自由球"
    : n <= 15
      ? "紅球"
      : ["黃", "綠", "棕", "藍", "粉", "黑"][n - 16] + "球";
}
const PI = Math.PI,
  R = 0.02625 * K,
  W = 2.78,
  H = 1.51,
  clamp = (x, a, b) => Math.max(a, Math.min(b, x));
let state = null,
  aim = {},
  mine = false,
  placement = false,
  drag = "",
  pending = false,
  previewTimer,
  toastTimer,
  animation,
  moving = false,
  previewing = false,
  dirty = false,
  invalid = false,
  stale = false;
let scene3d,
  view = "top",
  loading = false;
let token = localStorage.getItem("snooker-seat") || "";
const join = new URLSearchParams(location.hash.slice(1)).get("join");
function toast(msg) {
  $("toast").textContent = msg;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 3200);
}
async function api(action, fields = {}, auth = token) {
  const response = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Seat": auth },
    body: JSON.stringify({ action, version: state?.version, ...fields }),
    signal: AbortSignal.timeout(15000),
  });
  const data = await response.json();
  if (!response.ok) {
    const err = new Error(data.error || "連線失敗");
    err.status = response.status;
    throw err;
  }
  return data;
}
function receive(s) {
  if (state && s.rev < state.rev) return;
  if (!s.balls && state && !stale && s.online === state.online) return;
  stale = false;
  const changed = !state || s.version !== state.version || s.seat !== state.seat;
  if (s.balls) {
    state = s;
    if (changed || s.frames) {
      placement = false;
      drag = "";
      dirty = invalid = false;
      clearTimeout(previewTimer);
      previewTimer = null;
    }
    if (!dirty && !invalid) aim = { ...s.aim };
    if (s.frames) startAnimation(s);
    else {
      cancelAnimationFrame(animation);
      moving = false;
    }
  } else {
    state.online = s.online;
  }
  update();
  if (s.balls && !moving) draw();
}
async function poll() {
  try {
    if (!pending && !previewing) {
      const s = await api("state", { rev: stale ? undefined : state?.rev });
      if (stale && s.balls && state && s.rev < state.rev) state = null;
      if (!pending && !previewing) receive(s);
    }
  } catch (e) {
    stale = true;
    if (state) update();
    $("net").textContent = "連線中斷";
    $("note").textContent = e.status === 403 ? e.message : "正在重新連線…";
    if (e.status === 403) return;
  }
  setTimeout(poll, stale ? 1800 : moving ? 370 : 240);
}
async function act(action, fields = {}) {
  if (pending || moving) return;
  clearTimeout(previewTimer);
  previewTimer = null;
  pending = true;
  update();
  try {
    const s = await api(action, fields);
    dirty = false;
    invalid = false;
    receive(s);
    return true;
  } catch (e) {
    toast(e.message);
    return false;
  } finally {
    pending = false;
    update();
  }
}
function queue() {
  dirty = true;
  invalid = false;
  draw();
  controls();
  if (!previewTimer) previewTimer = setTimeout(preview, 35);
}
async function preview() {
  previewTimer = null;
  if (!dirty || pending || !mine || moving) return;
  if (previewing) {
    previewTimer = setTimeout(preview, 35);
    return;
  }
  previewing = true;
  const sent = JSON.stringify(aim);
  try {
    const s = await api("aim", { aim });
    if (!pending && JSON.stringify(aim) === sent && s.rev >= state.rev) {
      dirty = false;
      receive(s);
    } else if (dirty && !pending && s.version === state.version) {
      state.lines = s.lines;
      state.target = s.target;
      draw();
    }
  } catch (e) {
    if (!pending && JSON.stringify(aim) === sent) toast(e.message);
  } finally {
    previewing = false;
  }
}
function lowest() {
  return (
    aim.nom ||
    (state.opening
      ? 11
      : state.phase === 1
        ? Math.min(...Object.keys(state.balls).map(Number).filter(Boolean))
        : state.phase)
  );
}
function update() {
  if (!state) return;
  const s = state,
    local = !s.seat,
    wait = !local && !s.joined;
  mine = !stale && !pending && !s.frames && (local || (s.seat === s.player && s.joined));
  const can = mine && !s.choice && !s.winner;
  $("net").textContent = stale
    ? "重新連線中"
    : local
      ? "同機對戰"
      : wait
        ? "等待加入"
        : s.online
          ? "區網對戰"
          : "對手離線";
  $("net").className = !stale && s.online ? "live" : "";
  $("invite").hidden = s.seat === 2;
  $("invite").disabled = moving || pending;
  $("invite").querySelector("span").textContent = local ? "邀請對手" : "連線管理";
  $("rack").textContent = "第 " + (s.score[0] + s.score[1] + (s.winner ? 0 : 1)) + " 局";
  for (let i = 1; i <= 2; i++) {
    $("p" + i).classList.toggle("active", s.player === i);
    $("s" + i).textContent = s.points[i - 1];
    $("name" + i).textContent = local ? "玩家 " + i : s.seat === i ? "你" : wait ? "等待對手" : "對手";
    $("f" + i).textContent = "局數 " + s.score[i - 1] + (s.player === i ? " · 單桿 " + s.run : "");
  }
  $("turn").textContent = s.winner
    ? "P" + s.winner + " 獲勝"
    : moving
      ? "擊球中"
      : wait
        ? "等待對手"
        : s.player === s.seat
          ? "你的回合"
          : "P" + s.player + " 回合";
  if (document.fullscreenElement && s.choice && mine) document.exitFullscreen();
  const target = lowest();
  const ok = s.target === target || (!aim.nom && s.phase === 1 && s.target && s.target <= 15);
  $("note").textContent = stale
    ? "正在重新連線…"
    : wait
      ? "邀請朋友開啟連結加入"
      : moving
        ? "球停後自動判定"
        : invalid
          ? "請放在 D 區內並避開其他球"
          : placement
            ? "點 D 區擺放母球"
            : s.result +
              (s.winner || s.choice
                ? ""
                : (s.hand ? " · 母球在手" : "") +
                  (s.free ? " · 自由球" : "") +
                  " · 先碰" +
                  nameOf(target) +
                  (!ok && $("guide").checked
                    ? " · " + (s.target ? "預計碰" + nameOf(s.target) : "未碰球")
                    : ""));
  $("nomRow").hidden = !!s.choice || !!s.winner || (!s.free && s.phase !== 0);
  $("nomLabel").textContent = s.free ? "指定自由球" : "指定彩球";
  const sel = $("nom");
  if (sel.dataset.ids !== s.options.join()) {
    sel.dataset.ids = s.options.join();
    sel.replaceChildren(
      ...s.options.map((n) => new Option(nameOf(n) + (n ? " · " + (n - 14) + " 分" : ""), n)),
    );
  }
  sel.value = aim.nom;
  $("restore").hidden = s.choice !== "miss";
  $("pass").textContent = s.choice === "black" ? "對手先打" : "對手原位再打";
  $("accept").textContent = s.choice === "black" ? "我先打" : "接受球位";
  $("resetWhite").hidden = !(can && s.hand);
  $("tipFoot").textContent =
    view === "top" ? "拖曳球桌瞄準 · 可擺位時拖曳白球" : "WASD 移動 · Q / E 升降 · 雙擊變更視角中心";
  $("place").hidden = !(can && (s.hand || s.opening));
  $("place").textContent = placement ? "取消擺位" : "擺放母球";
  $("panel").disabled = !can;

  $("decision").hidden = !(s.choice && mine);
  $("fire").hidden = !$("decision").hidden;
  $("fire").disabled = !mine || invalid || placement;
  $("fire").querySelector("span").textContent = moving
    ? "擊球中…"
    : wait
      ? "等待對手加入"
      : !mine
        ? "等待對手"
        : s.winner
          ? "下一局"
          : placement
            ? "請先擺位"
            : "出桿";
  $("linkbox").hidden = !s.invite;
  $("link").value = s.invite;
  $("hint").textContent = s.joined
    ? "對手已入座。重新邀請會讓原連結失效，並釋出對手座位。"
    : "把這條連結傳給同一區網的朋友，對方用手機或電腦開啟就能加入。";
  $("b1").textContent = "紅 × " + Object.keys(s.balls).filter((n) => +n > 0 && +n < 16).length;
  for (let i = 16; i <= 21; i++) $("b" + i).classList.toggle("gone", !s.balls[i]);
  if ($("quick")) {
    $("quick").disabled = $("fire").disabled;
    $("quick").textContent = $("fire").querySelector("span").textContent;
  }
  controls();
}
function controls() {
  if (document.activeElement !== $("deg")) $("deg").value = Number(aim.angle.toFixed(3));
  for (const [id, v] of [
    ["angleInput", aim.angle],
    ["speed", aim.speed],
  ]) {
    const el = $(id);
    el.value = v;
    el.style.setProperty("--v", (100 * (v - el.min)) / (el.max - el.min) + "%");
  }

  $("speedText").textContent = aim.speed.toFixed(2) + " m/s";
  $("spin").textContent = aim.side.toFixed(1) + " / " + aim.high.toFixed(1) + " mm";
  $("dot").style.left = 50 + (40 * aim.side) / 14 + "%";
  $("dot").style.top = 50 - (40 * aim.high) / 14 + "%";
  for (const b of document.querySelectorAll("[data-spin]"))
    b.classList.toggle("selected", b.dataset.spin === [aim.side, aim.high].join(","));
}
function startAnimation(s) {
  cancelAnimationFrame(animation);
  moving = true;
  const start = performance.now() + (s.left - s.duration) * 1000;
  function play(t) {
    const f = clamp((t - start) / 1000 / s.duration, 0, 1) * (s.frames.length - 1);
    const i = Math.floor(f),
      a = s.frames[i],
      b = s.frames[Math.min(i + 1, s.frames.length - 1)];
    const frame = {};
    for (const [n, p] of Object.entries(a)) {
      const dest = b[n] || p;
      frame[n] = dest.map((v, k) => (p[k] ?? 0) + (v - (p[k] ?? 0)) * (f - i));
    }
    draw(frame, Math.max(0, start - t));
    if (f < s.frames.length - 1) animation = requestAnimationFrame(play);
  }
  play(performance.now());
}
function point(e) {
  const b = board.getBoundingClientRect();
  return [((e.clientX - b.left) / b.width - 0.5) * W, (0.5 - (e.clientY - b.top) / b.height) * H];
}
function spin(x, y) {
  const f = 14 / Math.max(14, Math.hypot(x, y));
  aim.side = x * f;
  aim.high = y * f;
  queue();
}
function nudge(d) {
  aim.angle = ((aim.angle + d + 540) % 360) - 180;
  queue();
}
function aimAt(x, y) {
  aim.angle = (Math.atan2(y - aim.y, x - aim.x) * 180) / PI;
  queue();
}
function move(e) {
  if (!drag || $("panel").disabled) return;
  const [x, y] = e.worldPoint || point(e);
  if (drag === "angle") aimAt(x, y);
  if (drag === "spin") {
    const b = $("pad").getBoundingClientRect();
    spin(35 * ((e.clientX - b.left) / b.width - 0.5), 35 * (0.5 - (e.clientY - b.top) / b.height));
  }
  if (drag === "place") {
    invalid =
      Math.abs(x) > 1.27 - R ||
      Math.abs(y) > 0.889 * K - R ||
      x > bx ||
      Math.hypot(x - bx, y) > arc ||
      Object.entries(state.balls).some(
        ([i, p]) => +i && Math.hypot(x - p[0], y - p[1]) < 2 * R + 0.00005,
      );
    if (!invalid) {
      aim.x = x;
      aim.y = y;
      queue();
    }
    update();
    draw();
  }
}
for (const el of [board, $("pad")]) {
  el.onpointerdown = (e) => {
    if ($("panel").disabled || drag || e.button !== 0) return;
    const [x, y] = point(e);
    el.setPointerCapture(e.pointerId);
    drag =
      el !== board
        ? "spin"
        : placement || ((state.hand || state.opening) && Math.hypot(aim.x - x, aim.y - y) < 0.055)
          ? "place"
          : "angle";
    move(e);
  };
  el.onpointermove = move;
  el.onlostpointercapture = () => {
    if (drag === "place") {
      placement = invalid;
      invalid = false;
      drag = "";
      update();
      draw();
    } else drag = "";
  };
}
$("place").onclick = () => {
  placement = !placement;
  invalid = false;
  update();
  draw();
};
$("auto").onclick = () => aimAt(...state.balls[lowest()]);
$("angleInput").oninput = (e) => {
  aim.angle = +e.target.value;
  queue();
};
$("deg").onchange = (e) => {
  aim.angle = clamp(+e.target.value, -180, 180);
  e.target.value = aim.angle;
  queue();
};
$("speed").oninput = (e) => {
  aim.speed = +e.target.value;
  queue();
};
$("nom").onchange = (e) => {
  aim.nom = +e.target.value;
  aimAt(...state.balls[lowest()]);
  update();
};
$("resetWhite").onclick = () => {
  [aim.x, aim.y] = state.balls[0];
  placement = invalid = false;
  queue();
  update();
};
$("guide").onchange = () => {
  update();
  draw();
};
for (const b of document.querySelectorAll("[data-d]")) b.onclick = () => nudge(+b.dataset.d);
for (const b of document.querySelectorAll("[data-spin]"))
  b.onclick = () => spin(...b.dataset.spin.split(",").map(Number));
$("fire").onclick = () => act(state.winner ? "next" : "shoot", { aim });
for (const id of ["pass", "accept", "restore"]) $(id).onclick = () => act(id);
document.onkeydown = (e) => {
  if (view !== "top" && scene3d && !$("popup").open && e.target.tagName !== "INPUT" && scene3d.key(e))
    return;
  if ($("popup").open || $("panel").disabled || ["INPUT", "SELECT"].includes(e.target.tagName) || drag)
    return;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    e.preventDefault();
    nudge((e.shiftKey ? 0.5 : 0.1) * (e.key === "ArrowLeft" ? 1 : -1));
  }
  if (e.code === "Space" && !e.repeat) {
    e.preventDefault();
    $("fire").click();
  }
};
function modal(help) {
  $("sharing").hidden = help;
  $("instructions").hidden = !help;
  $("popup").showModal();
}
$("help").onclick = () => modal(true);
document.querySelector(".close").onclick = () => $("popup").close();
$("invite").onclick = async () => {
  if (state.seat === 1 || (await act("invite"))) modal(false);
};
$("renew").onclick = async () => {
  if (!state.joined || confirm("將移除目前的對手並產生新連結，確定繼續？")) await act("invite");
};
$("disconnect").onclick = async () => {
  if (await act("local")) $("popup").close();
};
$("copyLink").onclick = async () => {
  $("link").select();
  try {
    await navigator.clipboard.writeText($("link").value);
  } catch {
    if (!document.execCommand("copy")) return;
  }
  $("copyLink").textContent = "已複製";
  setTimeout(() => ($("copyLink").textContent = "複製連結"), 1600);
};
for (const i of [1, 16, 17, 18, 19, 20, 21]) {
  const b = document.createElement(i === 1 ? "span" : "i");
  b.id = "b" + i;
  b.style.setProperty("--ball", colors[i]);
  if (i > 1) b.innerHTML = "<b>" + (i - 14) + "</b>";
  $("balls").append(b);
}
// Table artwork is cached separately so a moving ball only redraws the foreground.
const base = document.createElement("canvas");
function grad(g, x, y, u, v, ...cs) {
  const f = g.createLinearGradient(x, y, u, v);
  cs.forEach((c, i) => f.addColorStop(i / (cs.length - 1), c));
  return f;
}
function circle(g, x, y, r, c) {
  g.beginPath();
  g.arc(x, y, r, 0, 2 * PI);
  g.fillStyle = c;
  g.fill();
}
function rect(g, x, y, w, h, r, c) {
  g.beginPath();
  g.roundRect(x, y, w, h, r);
  g.fillStyle = c;
  g.fill();
}
function line(g, x, y, u, v, c, width = 0.002) {
  g.beginPath();
  g.moveTo(x, y);
  g.lineTo(u, v);
  g.strokeStyle = c;
  g.lineWidth = width;
  g.stroke();
}
function build() {
  base.width = board.width = Math.max(
    1200,
    Math.round(board.clientWidth * Math.min(2, devicePixelRatio) * 1.35),
  );
  base.height = board.height = Math.round((board.width * H) / W);
  const g = base.getContext("2d");
  g.scale(base.width / W, base.height / H);
  g.translate(W / 2, H / 2);
  rect(g, -W / 2, -H / 2, W, H, 0.102, "#050709");
  rect(
    g,
    -1.386,
    -0.751,
    2.772,
    1.494,
    0.098,
    grad(g, 0, -0.751, 0, 0.743, "#778591", "#212933", "#13191d", "#485460", "#1a1d25"),
  );
  rect(
    g,
    -1.38,
    -0.744,
    2.76,
    1.48,
    0.09,
    grad(g, -1.38, -0.744, 1.38, 0.74, "#353f49", "#10161c", "#26313f", "#151b21", "#414b53"),
  );
  rect(g, -1.325, -0.69, 2.65, 1.38, 0.056, "#10181f");
  const cloth = g.createRadialGradient(-0.15, -0.09, 0.18, 0, 0, 1.48);
  cloth.addColorStop(0, "#18834c");
  cloth.addColorStop(0.62, "#116d3e");
  cloth.addColorStop(1, "#06432c");
  rect(g, -1.31, -0.675, 2.62, 1.35, 0.05, cloth);
  // Fine deterministic felt texture.
  let seed = 746;
  const rand = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  for (let i = 0; i < 110000; i++) {
    g.fillStyle = i % 2 ? "#e8faff09" : "#00102110";
    g.fillRect(rand() * 2.56 - 1.28, rand() * 1.28 - 0.64, 0.002, 0.002);
  }
  line(g, bx, -0.635, bx, 0.635, "#c2fbff99", 0.002);
  g.beginPath();
  g.arc(bx, 0, arc, PI / 2, 1.5 * PI);
  g.stroke();
  function rail(x, y, rot, l, cutLeft, cutRight) {
    g.save();
    g.translate(x, y);
    g.rotate(rot);
    g.beginPath();
    g.moveTo(0, 0);
    g.lineTo(l, 0);
    g.lineTo(l + cutRight, -0.045);
    g.lineTo(-cutLeft, -0.045);
    g.closePath();
    g.fillStyle = grad(g, 0, -0.045, 0, 0, "#084926", "#128045", "#21a565", "#096835");
    g.shadowColor = "#00111bad";
    g.shadowBlur = base.width * 0.006;
    g.shadowOffsetY = base.height * 0.005;
    g.fill();
    g.shadowColor = "transparent";
    g.strokeStyle = "#8fe9f43d";
    g.lineWidth = 0.002;
    g.stroke();
    g.restore();
  }
  for (const s of [1, -1]) {
    rail(-1.194 * s, -0.635 * s, s > 0 ? 0 : PI, 1.134, 0.036, 0.014);
    rail(0.06 * s, -0.635 * s, s > 0 ? 0 : PI, 1.134, 0.014, 0.036);
    rail(1.27 * s, -0.559 * s, (s * PI) / 2, 1.118, 0.036, 0.036);
    for (let i = -3; i <= 3; i++) {}
  }
  for (const s of [1, -1]) {
    for (let i = -1; i <= 1; i++) {
      const x = i * 1.287,
        y = s * (i ? 0.652 : 0.683),
        r = i ? 0.072 : 0.065;
      circle(g, x, y, r + 0.009, "#505863");
      circle(g, x, y, r + 0.006, "#121820");
      circle(g, x, y, r, grad(g, x, y - r, x, y + r, "#000309", "#030609", "#101720"));
      circle(g, x, y, r * 0.86, "#010406");
    }
  }
  function diamond(x, y) {
    g.save();
    g.translate(x, y);
    g.rotate(PI / 4);
    g.fillStyle = "#c1cdd5";
    g.fillRect(-0.006, -0.006, 0.012, 0.012);
    g.restore();
  }
  ctx.setTransform(board.width / W, 0, 0, -board.height / H, board.width / 2, board.height / 2);
  if (!moving) draw();
}
function ball(n, x, y) {
  const g = ctx;
  g.save();
  g.translate(x, y);
  g.scale(R, -R);
  g.shadowColor = "#00131ee0";
  g.shadowBlur = board.width * 0.004;
  g.shadowOffsetY = board.width * 0.003;
  circle(g, 0, 0, 1, colors[n]);
  g.shadowColor = "transparent";
  const sheen = g.createRadialGradient(-0.32, -0.42, 0.04, 0, 0, 1);
  sheen.addColorStop(0, "#ffffff59");
  sheen.addColorStop(0.5, "#ffffff00");
  sheen.addColorStop(0.83, "#06101c30");
  sheen.addColorStop(1, "#02081090");
  circle(g, 0, 0, 1, sheen);
  circle(g, -0.37, -0.62, 0.12, "#ffffffa8");
  g.restore();
}
function track(points, color) {
  if (!points || points.length < 2) return;
  const g = ctx;
  g.save();
  g.lineWidth = Math.max(0.004, (0.95 * W) / board.clientWidth);
  g.strokeStyle = color;
  g.lineJoin = "round";
  g.lineCap = "round";
  g.beginPath();
  for (const [x, y] of points) g.lineTo(x, y);
  g.stroke();
  let gap = 0.22;
  for (let i = 1; i < points.length; i++) {
    const [x, y] = points[i - 1],
      [u, v] = points[i],
      l = Math.hypot(u - x, v - y);
    if (gap < l) {
      g.save();
      g.translate(x + ((u - x) * gap) / l, y + ((v - y) * gap) / l);
      g.rotate(Math.atan2(v - y, u - x));
      line(g, -0.021, -0.012, 0, 0, color, 0.005);
      line(g, -0.021, 0.012, 0, 0, color, 0.005);
      g.restore();
      gap += 0.36;
    }
    gap -= l;
  }
  const [x, y] = points.at(-1);
  g.beginPath();
  g.arc(x, y, R, 0, 2 * PI);
  g.stroke();
  g.restore();
}
function cue(back) {
  const g = ctx;
  g.save();
  g.translate(aim.x, aim.y);
  g.rotate((aim.angle * PI) / 180);
  g.scale(K, K);
  g.translate(-0.051 - back, -aim.side * 0.001);
  g.shadowColor = "#00172c";
  g.shadowBlur = board.width * 0.002;
  g.shadowOffsetY = board.width * 0.002;
  rect(
    g,
    -1.46,
    -0.01,
    1.46,
    0.02,
    0.004,
    grad(g, 0, -0.01, 0, 0.01, "#895726", "#e2b974", "#fff4ce", "#bd813b"),
  );
  g.shadowColor = "transparent";
  rect(
    g,
    -1.46,
    -0.014,
    0.95,
    0.028,
    0.003,
    grad(g, 0, -0.014, 0, 0.014, "#151015", "#622e1b", "#db9953", "#38222a"),
  );
  rect(g, -0.596, -0.014, 0.055, 0.028, 0, "#131821");
  rect(g, -0.58, -0.014, 0.009, 0.028, 0, "#ffde96");
  rect(g, -0.038, -0.01, 0.035, 0.02, 0.002, "#fffce0");
  rect(g, -0.005, -0.01, 0.007, 0.02, 0.002, "#4b9bdb");
  g.restore();
}
function draw(frame, back = 0) {
  if (scene3d && view !== "top" && state) {
    if (frame || !moving)
      scene3d.update({
        held: state.held,
        balls: frame || (state.winner ? state.balls : { ...state.balls, 0: [aim.x, aim.y] }),
        aim,
        back,
        moving: !!frame,
        cue: (!frame || back > 0) && !state.winner && !state.choice,
        lines: !frame && $("guide").checked ? state.lines : {},
        box: (placement || drag === "place") && state.hand,
      });
    return;
  }
  const g = ctx;
  g.clearRect(-W / 2, -H / 2, W, H);
  g.drawImage(base, -W / 2, H / 2, W, -H);
  if (!state || (!frame && moving)) return;
  const balls = frame || (state.winner ? state.balls : { ...state.balls, 0: [aim.x, aim.y] });
  if ((placement || drag === "place") && state.hand) {
    g.beginPath();
    g.arc(bx, 0, arc, PI / 2, PI * 1.5);
    g.fillStyle = "#dfff6038";
    g.fill();
  }
  if (!frame && $("guide").checked && !state.winner && !state.choice) {
    track(state.lines[0], "#88f3ffdc");
    if (state.target) track(state.lines[state.target], "#ffcf54ef");
  }
  if ((!frame || back > 0) && !state.winner && !state.choice) cue(back * 0.0004);
  for (const [n, [x, y, z = 0]] of Object.entries(balls)) {
    if (z <= -2 * R) continue;
    if (z < 0) {
      g.save();
      g.globalAlpha = Math.max(0, 1 + z / (2 * R));
      g.translate(x, y);
      g.scale(1 + z / (3 * R), 1 + z / (3 * R));
      ball(+n, 0, 0);
      g.restore();
    } else ball(+n, x, y);
  }
}
new ResizeObserver(build).observe(board);
build();
(async () => {
  if (join) {
    try {
      const reply = await api("join", {}, join);
      token = reply.key;
      localStorage.setItem("snooker-seat", token);
      history.replaceState(null, "", location.pathname);
    } catch (e) {
      // Reopening the same invitation in the browser that already claimed it.
      try {
        if (!token || (await api("state")).seat !== 2) throw e;
        history.replaceState(null, "", location.pathname);
      } catch {
        $("note").textContent = e.message;
        $("net").textContent = "未加入";
        return;
      }
    }
  }
  await poll();
  const preferred = localStorage.getItem("snooker-view") || (innerWidth >= 960 ? "orbit" : "top");
  if (state && preferred !== "top") setCamera(preferred);
})();
function tableClick(x, y) {
  if ($("panel").disabled) return;
  if (placement) {
    drag = "place";
    move({ worldPoint: [x, y] });
    drag = "";
    placement = invalid;
    invalid = false;
    update();
    draw();
  } else aimAt(x, y);
}
let pocketIndex = 0;
const mouths = [
  [1, -1],
  [0, -1],
  [-1, -1],
  [-1, 1],
  [0, 1],
  [1, 1],
];
async function setCamera(mode) {
  if (mode === "pocket") {
    if (view === "pocket") pocketIndex = (pocketIndex + 1) % 6;
    else if (state) {
      const entry = Object.values(state.lines)
        .map((path) => path.at(-1))
        .find((p) => p && Math.abs(p[1]) > 0.64);
      if (entry)
        pocketIndex = mouths.findIndex(
          ([x, y]) =>
            x === (Math.abs(entry[0]) < 0.1 ? 0 : Math.sign(entry[0])) && y === Math.sign(entry[1]),
        );
    }
  }
  if (loading) return;
  if (mode !== "top" && !scene3d) {
    loading = true;
    $("tips").hidden = false;
    $("tips").textContent = "載入 3D 球桌…";
    try {
      scene3d = await (await import("./world.js")).create($("world"), tableClick);
    } catch (e) {
      console.error(e);
      toast("無法載入 3D，請確認瀏覽器支援 WebGL 2");
      mode = "top";
    } finally {
      loading = false;
    }
  }
  view = mode;
  localStorage.setItem("snooker-view", mode);
  for (const b of document.querySelectorAll("[data-view]"))
    b.classList.toggle("selected", b.dataset.view === mode);
  board.hidden = view !== "top";
  $("world").hidden = $("tips").hidden = view === "top";
  $("tips").textContent = "拖曳旋轉 · 右鍵平移 · 滾輪縮放 · 點擊瞄準";
  if (view !== "top") scene3d.preset(view, aim, mouths[pocketIndex]);
  if (view === "pocket") $("tips").textContent = "再次按袋口切換下一袋 · 拖曳旋轉 · 滾輪縮放";
  if (state) update();
  if (!moving) draw();
}
for (const b of document.querySelectorAll("[data-view]")) b.onclick = () => setCamera(b.dataset.view);
const quick = document.createElement("button");
quick.id = "quick";
quick.textContent = "出桿";
$("arena").querySelector(".info").append(quick);
quick.onclick = () => $("fire").click();
$("fullscreen").onclick = async () => {
  if (document.fullscreenElement) await document.exitFullscreen();
  else
    try {
      await $("arena").requestFullscreen();
    } catch {
      toast("此瀏覽器不支援全螢幕");
    }
};
document.onfullscreenchange = () =>
  ($("fullscreen").textContent = document.fullscreenElement ? "退出全螢幕" : "全螢幕");
