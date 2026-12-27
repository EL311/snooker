"""One private socket to a persistent, independent NVIDIA Kit process per host."""

import atexit
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
from rules import Events

HERE = Path(__file__).resolve().parent
_lock = threading.Lock()
_worker = None


class Worker:
    def __init__(self):
        default = Path.home() / "kit-app-template/_build/linux-x86_64/release"
        root = Path(os.environ.get("OMNI_KIT_ROOT", default)).expanduser().resolve()
        kit = root / "kit/kit"
        if not kit.is_file() or not any((root / "extscache").glob("omni.physx-*")):
            raise RuntimeError(
                "請將 OMNI_KIT_ROOT 設為獨立 Kit release 目錄（含 kit/kit 和 extscache/omni.physx）"
            )
        self.log = tempfile.NamedTemporaryFile(prefix="billiards-kit-", suffix=".log", delete=False)
        self.sock, child = socket.socketpair()
        self.sock.settimeout(45)
        self.stream = self.sock.makefile("rwb")
        print("Omniverse Kit Headless · PhysX CPU", kit, "log", self.log.name, flush=True)
        with child:
            self.proc = subprocess.Popen(
                [
                    kit,
                    HERE / "billiards.kit",
                    "--no-window",
                    "--ext-folder",
                    root / "extscache",
                    "--ext-folder",
                    root / "kit/extsPhysics",
                    "--exec",
                    HERE / "kit_worker.py",
                ],
                pass_fds=(child.fileno(),),
                stdout=self.log,
                stderr=subprocess.STDOUT,
                env=dict(os.environ, BILLIARD_FD=str(child.fileno()), BILLIARD_ROOT=str(HERE.parent)),
                start_new_session=True,
            )
        try:
            print(self.read()["ready"], flush=True)
        except BaseException:
            self.close()
            raise

    def read(self):
        try:
            line = self.stream.readline()
            if not line:
                raise EOFError()
            data = json.loads(line)
        except (OSError, EOFError, ValueError) as e:
            raise RuntimeError(f"Kit 連線失敗，請檢查 {self.log.name}") from e
        if "error" in data:
            raise RuntimeError(f"{data['error']} · {self.log.name}")
        return data

    def close(self):
        try:
            self.stream.close()
        except OSError:
            pass
        self.sock.close()
        try:
            self.proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()


@atexit.register
def shutdown():
    global _worker
    if _worker:
        _worker.close()
        _worker = None


def simulate(positions, aim, held=None):
    global _worker
    with _lock:
        try:
            if not _worker:
                _worker = Worker()
            _worker.stream.write(
                json.dumps([positions, aim, held or {}], allow_nan=False).encode() + b"\n"
            )
            _worker.stream.flush()
            result = _worker.read()
        except (RuntimeError, OSError) as e:
            shutdown()
            print("PhysX", e, flush=True)
            raise ValueError("PhysX 運算失敗，請查看主機終端機的 Kit 記錄") from e
    events = Events()
    first_step = None
    for tick, a, b in result["contacts"]:
        events.contact(a, b)
        if hasattr(events, "simultaneous") and min(a, b) == 0:
            if first_step is None:
                first_step = tick
            if tick == first_step:
                events.simultaneous.add(max(a, b))
    events.sunk.update(result["sunk"])
    if hasattr(events, "crossed"):
        events.crossed.update(result["crossed"])
        events.off.update(result["off"])
    else:
        events.sunk.update(result["off"])
    frames = [{int(n): p for n, p in f.items()} for f in result["frames"]]
    lines = {}
    for n in {0, events.first}:
        points = []
        for f in frames:
            if n not in f:
                break
            p = f[n]
            if len(p) > 2 and p[2] < -0.01:
                break
            if not points or points[-1] != p[:2]:
                points.append(p[:2])
        if points:
            lines[n] = points
    end = {int(n): tuple(p) for n, p in result["end"].items()}
    return end, events, frames, lines
