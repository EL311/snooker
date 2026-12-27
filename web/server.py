"""One table per process. Only the host computes shots and adjudicates turns."""

import argparse
import copy
import ipaddress
import json
import math
import secrets
import subprocess
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from physics import RATE, default_aim, simulate
from rules import Rack, placement_error, layout, settle

ROOT = Path(__file__).parent
STATIC = {
    "/": ("index.html", "text/html"),
    "/game.js": ("game.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
STATIC.update(
    {
        "/world.js": ("world.js", "text/javascript"),
        "/vendor/three.module.min.js": ("vendor/three.module.min.js", "text/javascript"),
        "/vendor/THREE-LICENSE.txt": ("vendor/THREE-LICENSE.txt", "text/plain"),
        "/table.json.gz": ("table.json.gz", "application/json"),
    }
)


def key():
    return secrets.token_urlsafe(24)


def lan_address():
    try:
        interfaces = json.loads(
            subprocess.check_output(["ip", "-j", "-4", "addr", "show", "up"], timeout=2)
        )
        choices = []
        for dev in interfaces:
            for info in dev["addr_info"]:
                addr = ipaddress.ip_address(info["local"])
                if info["scope"] == "global" and addr.is_private and not addr.is_loopback:
                    choices.append((not dev["ifname"].startswith(("en", "wl", "eth")), str(addr)))
        if choices:
            return min(choices)[1]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


class Table:
    def __init__(self, port=8766, address=None):
        self.port = port
        self.address = address
        self.lock = threading.Lock()
        self.host = key()
        self.guest = self.invite = None
        self.listener = None
        self.seen = 0
        self.score = [0, 0]
        self.rev = self.version = 0
        self.motion = None
        self.reset(1)

    def reset(self, player):
        self.game = Rack(player=player)
        self.held = {}
        self.balls = layout()
        self.turn()

    def turn(self):
        self.version += 1
        self.aim = default_aim(self.balls, self.game)
        self.preview = (
            None if self.game.winner or self.game.choice else simulate(self.balls, self.aim, self.held)
        )
        self.rev += 1

    def enable(self):
        if not self.listener:
            addr = self.address or lan_address()
            if not addr:
                raise ValueError("找不到區網位址，請連上 Wi-Fi 或指定 --address")
            try:
                self.listener = serve(self, addr, self.port)
            except OSError:
                raise ValueError("無法監聽此位址，請確認網路或換一個連接埠")
        self.invite = key()
        self.guest = None
        self.seen = 0
        self.rev += 1

    def link(self):
        return (
            f"http://{self.listener.server_address[0]}:{self.port}/#join={self.invite}"
            if self.invite
            else ""
        )

    def disable(self):
        if self.listener:
            self.listener.shutdown()
            self.listener.server_close()
        self.listener = self.guest = self.invite = None
        self.rev += 1

    def validate(self, params):
        if not isinstance(params, dict):
            raise ValueError("缺少擊球參數")
        a = {}
        for k, lim in [
            ("angle", 180),
            ("speed", 8),
            ("side", 14),
            ("high", 14),
            ("x", 1.27),
            ("y", 0.635),
        ]:
            v = params.get(k)
            if type(v) not in (int, float) or not -lim <= v <= lim:
                raise ValueError("擊球參數超出範圍")
            a[k] = v
        if a["speed"] < 0.3 or math.hypot(a["side"], a["high"]) > 14.00001:
            raise ValueError("請調整力道或擊球點")
        a["nom"] = params.get("nom", 0)
        if type(a["nom"]) != int or a["nom"] not in self.game.options(self.balls):
            raise ValueError("請指定合法目標球")
        if self.game.hand or self.game.opening:
            err = placement_error(
                a["x"], a["y"], [p for n, p in self.balls.items() if n], self.game.opening
            )
            if err:
                raise ValueError("請在 D 區內擺位" if err == "box" else "請避開庫邊及其他球")
        else:
            a["x"], a["y"] = self.balls[0]
        return a

    def finish(self):
        if self.motion and time.monotonic() >= self.motion["end"]:
            self.game, self.balls = self.motion["final"]
            for i, p in self.motion["frames"][-1].items():
                if len(p) >= 3 and p[2] < -0.03 and i not in self.balls and i:
                    self.held[i] = p[:3]
            if self.game.winner:
                self.score[self.game.winner - 1] += 1
            self.motion = None
            self.turn()

    def request(self, data, token, local):
        with self.lock:
            self.finish()
            action = data.get("action")
            if action == "join" and self.invite and token == self.invite:
                self.guest = key()
                self.invite = None
                self.seen = time.monotonic()
                self.rev += 1
                return {"key": self.guest}
            if local and token == self.host:
                seat = 1 if self.listener else 0
            elif self.guest and token == self.guest:
                seat = 2
                self.seen = time.monotonic()
            else:
                raise PermissionError("連結已失效，請向主機取得新的邀請")
            if action == "state":
                return self.state(data, seat)
            if self.motion:
                raise ValueError("球還在移動")
            if action in ("invite", "local"):
                if seat == 2:
                    raise PermissionError("僅限主機操作")
                if action == "invite":
                    self.enable()
                else:
                    self.disable()
                return self.state({}, 1 if self.listener else 0)
            g = self.game
            if seat and (seat != g.player or not self.guest):
                raise ValueError("尚未輪到你")
            if data.get("version") != self.version:
                raise ValueError("球局已更新")
            if action == "next" and g.winner:
                self.reset(1 + sum(self.score) % 2)
            elif action in ("accept", "pass", "restore") and g.choice:
                self.balls = g.decide(action, self.balls)
                for n in self.balls:
                    self.held.pop(n, None)
                self.turn()
            elif action in ("aim", "shoot") and not (g.winner or g.choice):
                a = self.validate(data.get("aim"))
                if a != self.aim:
                    self.preview = simulate(self.balls, a, self.held)
                    self.aim = a
                    self.rev += 1
                if action == "shoot":
                    after = copy.deepcopy(g)
                    p = settle(after, self.balls, a, self.preview)
                    frames = self.preview[2]
                    duration = max(
                        0.5, (len(frames) - 1) / RATE * (1 if self.preview[1].sunk else 0.65)
                    )
                    self.motion = dict(
                        frames=frames,
                        final=(after, p),
                        duration=duration,
                        end=time.monotonic() + duration + 0.24,
                    )
                    self.rev += 1
            else:
                raise ValueError("目前不能執行這個動作")
            return self.state({}, seat)

    def state(self, data, seat):
        s = dict(rev=self.rev, seat=seat, online=bool(self.guest and time.monotonic() - self.seen < 6))
        if data.get("rev") == self.rev:
            return s
        g = self.game
        s.update(
            version=self.version,
            joined=bool(self.guest),
            invite=self.link() if seat == 1 else "",
            balls=self.balls,
            held=dict(self.held),
            aim=self.aim,
            score=self.score.copy(),
            player=g.player,
            hand=g.hand,
            opening=g.opening,
            points=g.points,
            run=g.run,
            phase=g.phase,
            free=g.free,
            options=g.options(self.balls),
            result=g.result,
            choice=g.choice,
            winner=g.winner,
            lines=self.preview[3] if self.preview and not self.motion else {},
            target=self.preview[1].first if self.preview else 0,
        )
        if self.motion:
            s.update(
                frames=self.motion["frames"],
                duration=self.motion["duration"],
                left=self.motion["end"] - time.monotonic(),
            )
        return s


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(6)

    def log_message(self, *args):
        pass

    def send(self, code, body, mime="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        if self.path == "/table.json.gz":
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in STATIC:
            return self.send(404, {})
        name, mime = STATIC[self.path]
        self.send(200, (ROOT / name).read_bytes(), mime)

    def do_POST(self):
        if self.path != "/api" or self.headers.get("Content-Type") != "application/json":
            return self.send(400, {})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
            token = self.headers.get("X-Seat", "")
            # Only the loopback listener with an explicit local Host may host.
            if self.server.local:
                port = self.server.server_port
                if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                    raise PermissionError("請使用主機網址")
                token = self.server.table.host
            reply = self.server.table.request(data, token, self.server.local)
        except PermissionError as e:
            return self.send(403, dict(error=str(e)))
        except (ValueError, RecursionError) as e:
            return self.send(400, dict(error=str(e) or "無效要求"))
        self.send(200, reply)


def serve(table, address, port):
    http = ThreadingHTTPServer((address, port), Handler)
    http.table = table
    http.local = address == "127.0.0.1"
    threading.Thread(target=http.serve_forever, args=(0.1,), daemon=True).start()
    return http


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--address", type=ipaddress.IPv4Address, help="LAN interface IPv4")
    ap.add_argument("--lan", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    if args.address and (
        args.address.is_loopback or not args.address.is_private or args.address.is_unspecified
    ):
        ap.error("請指定區域網路的 IPv4")
    if not 1 <= args.port <= 65535:
        ap.error("請指定有效的連接埠")
    try:
        t = Table(args.port, str(args.address) if args.address else None)
    except ValueError as exc:
        ap.error(str(exc))
    try:
        control = serve(t, "127.0.0.1", args.port)
    except OSError:
        ap.error("連接埠無法使用，請試試 --port 8767")
    url = f"http://127.0.0.1:{args.port}/"
    try:
        if args.lan:
            t.enable()
            print("對手加入網址", t.link(), flush=True)
        print("主機專用網址", url, "\nCtrl+C 關閉球桌", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    except ValueError as e:
        ap.error(str(e))
    finally:
        t.disable()
        control.shutdown()
        control.server_close()


if __name__ == "__main__":
    main()
