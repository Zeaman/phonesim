#!/usr/bin/env python3
"""phonesim: runs an app inside a phone, in the browser.

    phonesim                         the app in this folder
    phonesim path/to/project         finds the app in the project (a few folders deep)
    phonesim http://localhost:8081   an app that is already being served

What it does with each kind of app:
  Flutter    builds it for the web, rebuilds after every saved change and
             reloads the phone. The first build takes a few minutes.
  Expo       starts Expo's web server, which updates the phone as you save.
             Uses the Node version in .nvmrc when nvm has it.
  Web build  shows an existing build (build/web, dist, ...) and reloads the
             phone when it is rebuilt.

It runs apps for the web, not .apk files: an .apk needs an Android emulator
or a real phone.
"""
from __future__ import annotations

import argparse
import functools
import glob
import http.server
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

BUILD_DIRS = (".", "build/web", "app/build/web", "dist", "web-build", "out", "www", "public")
DEFAULT_PORT = 8090
EXPO_PORT = 8081
PORT_TRIES = 20
# Name, width and height in CSS pixels.
DEVICES = [("Galaxy A17", 412, 892), ("Small phone", 360, 640), ("Large phone", 430, 932), ("Tablet", 800, 1280)]
# Folders never searched for an app: generated, vendored or platform code.
SKIP_DIRS = {"node_modules", "build", "dist", "android", "ios", "linux", "macos", "windows", "__pycache__"}
SEARCH_DEPTH = 3
FLUTTER_SOURCES = ("lib", "assets", "web", "pubspec.yaml")
DEBOUNCE_S = 1.5
GENERIC_NAMES = {"app", "mobile", "web", "client", "frontend"}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>__TITLE__ · phone simulator</title>
<style>
html, body { height: 100%; margin: 0; overflow: hidden; background: #1A1D21; }
/* Scrolls when zoomed in past the window; margin: auto centres the phone otherwise. */
#stage { position: absolute; inset: 0; overflow: auto; display: grid; }
#sizer { position: relative; margin: auto; }
#phone { position: absolute; left: 0; top: 0; transform-origin: 0 0; box-sizing: content-box; border: 12px solid #3A3F4A; border-radius: 44px; overflow: hidden; background: #000; }
#phone iframe { display: block; width: 100%; height: 100%; border: 0; }
#tools { position: absolute; left: 16px; top: 16px; z-index: 1; display: flex; flex-direction: column; gap: 8px; }
#tools select, #tools button, #state { min-height: 44px; padding: 0 14px; border: 0; border-radius: 12px; background: #3A3F4A; color: #fff; font: 600 14px system-ui, sans-serif; white-space: nowrap; cursor: pointer; }
#tools select:hover, #tools button:hover:enabled { background: #4B5261; }
#tools select:focus-visible, #tools button:focus-visible { outline: 3px solid #B9F6CA; }
#tools button:disabled { opacity: 0.4; cursor: default; }
#zoom { display: flex; gap: 4px; }
#zoom button { min-width: 44px; padding: 0 10px; font-size: 18px; }
#zoom #fit { flex: 1; font-size: 14px; font-variant-numeric: tabular-nums; }
#state { display: flex; align-items: center; background: #2E5E3A; cursor: default; }
#error { position: fixed; left: 0; right: 0; bottom: 0; z-index: 2; margin: 0; max-height: 40vh; overflow: auto; padding: 10px 14px; background: #B3261E; color: #fff; font: 12px/1.4 monospace; white-space: pre-wrap; }
#state[hidden], #error[hidden] { display: none; }
@media (max-width: 760px) { #tools { flex-direction: row; flex-wrap: wrap; justify-content: center; left: 8px; right: 8px; top: 6px; } }
</style></head>
<body>
<div id="tools"><select id="device" aria-label="Phone size"></select><button id="turn">Rotate</button><button id="reload">Reload app</button><div id="zoom" role="group" aria-label="Zoom"><button id="zoomout" aria-label="Zoom out" title="Zoom out">−</button><button id="fit" title="Fit the phone to the window"></button><button id="zoomin" aria-label="Zoom in" title="Zoom in">+</button></div><div id="state" role="status" hidden>Building…</div></div>
<div id="stage"><div id="sizer"><div id="phone"><iframe title="__TITLE__" allow="camera; microphone; geolocation; clipboard-read; clipboard-write; fullscreen"></iframe></div></div></div>
<pre id="error" role="alert" hidden></pre>
<script>
const devices = __DEVICES__, src = __SRC__, live = __LIVE__, $ = (id) => document.getElementById(id);
const phone = $('phone'), frame = phone.firstElementChild, stage = $('stage'), sizer = $('sizer');
const remember = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch { return null; } };
// Zoom only changes how big the phone looks: the app still sees the phone's own screen size.
const ZOOMS = [0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3];
let turned = false, zoom = Number(remember('phonesim-zoom')) || 0, scale = 1;  // zoom 0: fit the window
devices.forEach(([name, w, h], i) => $('device').add(new Option(`${name} ${w}\\u00d7${h}`, i)));
$('device').value = devices[remember('phonesim-device')] ? remember('phonesim-device') : 0;
function fit() {
  let [, w, h] = devices[$('device').value]; if (turned) [w, h] = [h, w];
  stage.style.top = matchMedia('(max-width: 760px)').matches ? $('tools').offsetHeight + 12 + 'px' : '';
  const box = stage.getBoundingClientRect();  // the whole view: a fitted phone needs no scrollbars
  const fitted = Math.max(0.1, Math.min(1, (box.height - 16) / (h + 24), (box.width - 16) / (w + 24)));
  scale = zoom || fitted;
  phone.style.width = w + 'px'; phone.style.height = h + 'px'; phone.style.transform = `scale(${scale})`;
  sizer.style.width = (w + 24) * scale + 'px'; sizer.style.height = (h + 24) * scale + 'px';
  $('fit').textContent = (zoom ? '' : 'Fit ') + Math.round(scale * 100) + '%';
  $('fit').title = zoom ? 'Back to fit the window' : 'Fits the window';
  $('zoomout').disabled = scale <= ZOOMS[0]; $('zoomin').disabled = scale >= ZOOMS[ZOOMS.length - 1];
}
function setZoom(next) {  // keeps the middle of the view in the middle
  const cx = (stage.scrollLeft + stage.clientWidth / 2) / stage.scrollWidth, cy = (stage.scrollTop + stage.clientHeight / 2) / stage.scrollHeight;
  zoom = next; remember('phonesim-zoom', String(next)); fit();
  stage.scrollLeft = cx * stage.scrollWidth - stage.clientWidth / 2; stage.scrollTop = cy * stage.scrollHeight - stage.clientHeight / 2;
}
$('zoomin').onclick = () => setZoom(ZOOMS.find((z) => z > scale + 0.001) ?? ZOOMS[ZOOMS.length - 1]);
$('zoomout').onclick = () => setZoom([...ZOOMS].reverse().find((z) => z < scale - 0.001) ?? ZOOMS[0]);
$('fit').onclick = () => setZoom(0);
$('device').onchange = (e) => { remember('phonesim-device', e.target.value); fit(); };
$('turn').onclick = () => { turned = !turned; fit(); };
$('reload').onclick = () => { frame.src = src; };
addEventListener('resize', fit); fit(); frame.src = src;
if (live) {  // reload the app by itself after a new build; show building and build errors
  let seen;
  setInterval(async () => {
    try {
      const s = await (await fetch('/__phonesim/build')).json();
      if (seen && s.stamp !== seen) frame.src = src;
      seen = s.stamp;
      $('state').hidden = s.state !== 'building';
      $('error').hidden = s.state !== 'failed';
      $('error').textContent = s.state === 'failed' ? 'Build failed (the phone shows the last good build):\\n' + s.message : '';
    } catch {}
  }, 1500);
}
</script></body></html>"""

# Shown in the phone until the first build exists; reloads itself when it does.
WAITING = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;height:100vh;display:grid;place-items:center;padding:24px;box-sizing:border-box;background:#1A1D21;color:#fff;font:16px/1.5 system-ui,sans-serif;text-align:center">
<div><b>Building the app for the web…</b><br>The first build can take a few minutes.<br>The app opens here when it is ready.</div>
<script>setInterval(async () => { try { if ((await (await fetch('/__phonesim/build')).json()).stamp !== '0') location.reload(); } catch {} }, 1500);</script>
</body></html>""".encode()


def page(title: str, src: str, live: bool) -> bytes:
    html = PAGE
    for key, value in {"__TITLE__": title.replace("<", "&lt;").replace('"', "&quot;"), "__DEVICES__": json.dumps(DEVICES),
                       "__SRC__": json.dumps(src).replace("<", "\\u003c"), "__LIVE__": json.dumps(live)}.items():
        html = html.replace(key, value)
    return html.encode()


class Status:
    """What the simulator shows over the phone: ready, building, or failed with the error."""

    def __init__(self) -> None:
        self.state, self.message = "ready", ""

    def set(self, state: str, message: str = "") -> None:
        self.message, self.state = message, state


def log(text: str) -> None:
    print(time.strftime("%H:%M:%S"), text, flush=True)


# ---------------------------------------------------------------- finding the app

def project_kind(folder: Path) -> str | None:
    pubspec = folder / "pubspec.yaml"
    if pubspec.is_file() and "sdk: flutter" in pubspec.read_text(errors="ignore"):
        return "Flutter"
    package = folder / "package.json"
    if package.is_file():
        try:
            data = json.loads(package.read_text(errors="ignore"))
        except ValueError:
            return None
        if "expo" in {**data.get("dependencies", {}), **data.get("devDependencies", {})}:
            return "Expo"
    return None


def find_project(target: Path) -> tuple[str, Path] | None:
    """The Flutter or Expo app in target or a few folders below it."""
    kind = project_kind(target)
    if kind:
        return kind, target
    found = []
    for dirpath, dirnames, _ in os.walk(target):
        here = Path(dirpath)
        depth = len(here.relative_to(target).parts)
        kind = project_kind(here) if depth else None
        if kind:
            found.append((kind, here))
        dirnames[:] = [] if kind or depth >= SEARCH_DEPTH else \
            sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
    if len(found) > 1:
        sys.exit("phonesim: there is more than one app here. Choose one:\n" +
                 "\n".join(f"  phonesim {os.path.relpath(root)}    ({kind})" for kind, root in found))
    return found[0] if found else None


def find_build(target: Path) -> Path:
    for sub in BUILD_DIRS:
        folder = target / sub
        # A Flutter project's own web/index.html is a template, never a build.
        if (folder / "index.html").is_file() and "$FLUTTER_BASE_HREF" not in (folder / "index.html").read_text(errors="ignore"):
            return folder.resolve()
    sys.exit(f"phonesim: no Flutter app, Expo app or web build found in {target}.")


def app_title(root: Path) -> str:
    """sena_seble rather than app, bahireHASAB_app rather than v1.2.0."""
    for folder in (root, *root.parents):
        name = folder.name
        if name and name.lower() not in GENERIC_NAMES and not (name[:1] in "vV" and name[1:2].isdigit()):
            return name
    return root.name


def free_port(start: int) -> int:
    for port in range(start, start + PORT_TRIES):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    sys.exit(f"phonesim: no free port between {start} and {start + PORT_TRIES - 1}.")


# ---------------------------------------------------------------- Flutter

def find_flutter(root: Path, given: Path | None) -> Path:
    if given:
        return given
    for found in (os.environ.get("FLUTTER"), shutil.which("flutter")):
        if found:
            return Path(found)
    for folder in (root, *root.parents):  # e.g. ai_jobs/flutter_sdk next to my_projects
        for name in ("flutter_sdk", "flutter"):
            candidate = folder / name / "bin" / "flutter"
            if candidate.is_file():
                return candidate
    sys.exit("phonesim: Flutter not found. Put it on PATH, set FLUTTER, or pass --flutter /path/to/flutter/bin/flutter.")


class FlutterApp:
    def __init__(self, root: Path, flutter: Path, status: Status, children: set) -> None:
        self.root, self.flutter, self.status, self.children = root, flutter, status, children
        self.out = root / "build" / "web"

    def sources(self) -> dict[str, int]:
        snap = {}
        for name in FLUTTER_SOURCES:
            path = self.root / name
            files = [path] if path.is_file() else [Path(d, f) for d, _, fs in os.walk(path) for f in fs]
            for file in files:
                try:
                    snap[str(file)] = file.stat().st_mtime_ns
                except OSError:
                    pass
        return snap

    def is_current(self, snap: dict[str, int]) -> bool:
        built = self.out / "main.dart.js"
        return built.is_file() and max(snap.values(), default=0) <= built.stat().st_mtime_ns

    def build(self) -> None:
        self.status.set("building")
        log("building the app for the web...")
        started = time.time()
        command = [str(self.flutter), "build", "web", "--release", "--no-wasm-dry-run"]
        for attempt in (command, command[:-1]):  # older Flutter has no --no-wasm-dry-run
            proc = subprocess.Popen(attempt, cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, start_new_session=True)
            self.children.add(proc)
            output, _ = proc.communicate()
            self.children.discard(proc)
            if proc.returncode == 0 or "wasm-dry-run" not in output:
                break
        took = time.time() - started
        if proc.returncode == 0:
            self.status.set("ready")
            log(f"built in {took:.0f}s, the phone reloads")
        elif proc.returncode > 0:
            lines = [line for line in output.splitlines() if line.strip()]
            errors = [line for line in lines if "error" in line.lower()] or lines
            self.status.set("failed", "\n".join(errors[-25:]))
            log(f"build FAILED after {took:.0f}s (the phone keeps the last good build):\n" + "\n".join(errors[-12:]))

    def run(self, rebuild: bool, watch: bool) -> None:
        last = self.sources()
        if rebuild or not self.is_current(last):
            self.build()
        else:
            log("the last build is current, no build needed")
        if not watch:
            return
        log(f"watching {', '.join(FLUTTER_SOURCES)} for changes")
        while True:
            time.sleep(1)
            current = self.sources()
            if current == last:
                continue
            while True:  # wait until files stop changing
                time.sleep(DEBOUNCE_S)
                settled = self.sources()
                if settled == current:
                    break
                current = settled
            changed = sorted(p for p in current.keys() | last.keys() if current.get(p) != last.get(p))
            log("changed: " + ", ".join(os.path.relpath(p, self.root) for p in changed[:5]) +
                (f" (+{len(changed) - 5} more)" if len(changed) > 5 else ""))
            self.build()
            # The state that was built: edits saved during the build trigger the next one.
            last = current


# ---------------------------------------------------------------- Expo

def node_env(root: Path) -> dict[str, str]:
    """The environment with the Node version from .nvmrc first on PATH, when nvm has it."""
    env = dict(os.environ)
    nvmrc = next((f / ".nvmrc" for f in (root, *root.parents) if (f / ".nvmrc").is_file()), None)
    if not nvmrc:
        return env
    wanted = nvmrc.read_text().strip().lstrip("v")
    nvm_dir = Path(os.environ.get("NVM_DIR", Path.home() / ".nvm"))
    matches = sorted(glob.glob(str(nvm_dir / "versions" / "node" / f"v{wanted}*" / "bin")))
    if matches:
        env["PATH"] = matches[-1] + os.pathsep + env.get("PATH", "")
        log(f"using Node {Path(matches[-1]).parent.name} from .nvmrc")
    else:
        log(f"warning: {nvmrc} asks for Node {wanted}, which nvm does not have (nvm install {wanted})")
    return env


def start_expo(root: Path, children: set) -> str:
    env = node_env(root)
    if not shutil.which("npx", path=env["PATH"]):
        sys.exit("phonesim: npx not found. Install Node.js.")
    port = free_port(EXPO_PORT)
    env.update(BROWSER="none", EXPO_NO_TELEMETRY="1", EXPO_OFFLINE="1")
    log(f"starting Expo's web server on port {port}...")
    proc = subprocess.Popen(["npx", "expo", "start", "--web", "--port", str(port)], cwd=root, env=env,
                            stdin=subprocess.DEVNULL, start_new_session=True)
    children.add(proc)
    url = f"http://localhost:{port}"
    deadline = time.time() + 300
    while time.time() < deadline:
        if proc.poll() is not None:
            sys.exit("phonesim: Expo stopped before its web server started (see its messages above).")
        try:
            with urllib.request.urlopen(url + "/status", timeout=2) as reply:
                if b"running" in reply.read():
                    return url
        except OSError:
            pass
        time.sleep(1)
    sys.exit("phonesim: Expo's web server did not start within 5 minutes.")


# ---------------------------------------------------------------- serving

class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
        ".json": "application/json", ".onnx": "application/octet-stream",
    }

    def __init__(self, *args, simulator: bytes, build: Path | None, status: Status, **kwargs):
        self.simulator, self.build, self.status = simulator, build, status
        super().__init__(*args, directory=str(build or "/nonexistent"), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if path == "/__phonesim/build" and self.build:
            stamps = [f.stat().st_mtime_ns for f in (self.build / "index.html", self.build / "main.dart.js") if f.exists()]
            body = {"stamp": str(max(stamps, default=0)), "state": self.status.state, "message": self.status.message}
            return self._send(json.dumps(body).encode(), "application/json")
        if path == "/" and "phonesim=1" not in query:
            return self._send(self.simulator, "text/html; charset=utf-8")
        if self.build and not (self.build / "index.html").is_file():
            return self._send(WAITING, "text/html; charset=utf-8")
        if self.build and "." not in path.rsplit("/", 1)[-1] and not Path(self.translate_path(path)).exists():
            self.path = "/index.html"  # page addresses inside a single-page app
        super().do_GET()

    def log_message(self, *args) -> None:
        pass


def open_browser(url: str) -> None:
    """On the computer the user sits at: VS Code's helper when connected through
    VS Code, the desktop browser when local, and only the address over plain SSH."""
    helper = os.environ.get("BROWSER", "")
    if not helper and os.environ.get("VSCODE_IPC_HOOK_CLI"):
        found = glob.glob(str(Path.home() / ".vscode-server/cli/servers/Stable-*/server/bin/helpers/browser.sh"))
        found = [f for f in found if "staging" not in f]
        helper = max(found, key=os.path.getmtime) if found else ""
    if not helper and not os.environ.get("SSH_CONNECTION") and os.environ.get("DISPLAY"):
        helper = "xdg-open"
    if helper:
        try:
            subprocess.Popen([helper, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


def stop_on_sigterm(*_) -> None:
    raise KeyboardInterrupt


def main() -> None:
    parser = argparse.ArgumentParser(prog="phonesim", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("app", nargs="?", default=".", help="project folder, web build folder or http address")
    parser.add_argument("--port", type=int, help=f"simulator port (default: first free one from {DEFAULT_PORT})")
    parser.add_argument("--no-open", action="store_true", help="only print the address, do not open a browser")
    parser.add_argument("--no-watch", action="store_true", help="Flutter: build once if needed, then stop watching for changes")
    parser.add_argument("--rebuild", action="store_true", help="Flutter: build afresh at start, even if the last build is current")
    parser.add_argument("--flutter", type=Path, help="the flutter command (default: PATH, $FLUTTER, or a flutter_sdk folder above the project)")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, stop_on_sigterm)

    status, children = Status(), set()
    try:
        if args.app.endswith(".apk"):
            sys.exit("phonesim: an .apk only runs on Android. Give the project folder instead.")
        flutter_app, kind = None, "web"
        if args.app.startswith(("http://", "https://")):
            build, title, src, live = None, args.app, args.app, False
        else:
            target = Path(args.app).expanduser().resolve()
            if not target.is_dir():
                sys.exit(f"phonesim: {target} is not a folder.")
            kind, root = find_project(target) or ("web build", target)
            title, src, live = app_title(root), "/?phonesim=1", True
            if kind == "Flutter":
                flutter_app = FlutterApp(root, find_flutter(root, args.flutter), status, children)
                build = flutter_app.out
            elif kind == "Expo":
                build, live = None, False
                src = start_expo(root, children) + "/?phonesim=1"
            else:
                build = find_build(target)

        handler = functools.partial(Handler, simulator=page(title, src, live), build=build, status=status)
        ports = [args.port] if args.port else range(DEFAULT_PORT, DEFAULT_PORT + PORT_TRIES)
        for port in ports:
            try:
                server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
                break
            except OSError:
                continue
        else:
            sys.exit(f"phonesim: port {ports[0]} is in use, choose another with --port.")

        url = f"http://localhost:{server.server_port}"
        print(f"{title} ({kind}) is running in the phone simulator: {url}\nPress Ctrl+C to stop.", flush=True)
        if not args.no_open:
            open_browser(url)
        if flutter_app:
            threading.Thread(target=flutter_app.run, args=(args.rebuild, not args.no_watch), daemon=True).start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        for proc in list(children):
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass


if __name__ == "__main__":
    main()
