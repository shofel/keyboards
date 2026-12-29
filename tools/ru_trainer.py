#!/usr/bin/env python3
"""Launch the offline Cantor word trainer. Stdlib only; no firmware changes."""
import argparse
import html
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "apps/ru-trainer"
HOST = "127.0.0.1"
PORT = 48917
IDENTITY = "cantor-ru-word-trainer-v1"
IDLE_SECONDS = 90
FILES = {"index.html", "style.css", "app.mjs", "core.mjs", "layout.json", "guide.html", "icon.svg"}


def reference_html():
    # No copied switch instructions: serve the generated source verbatim.
    source = (ROOT / "docs/reference.md").read_text()
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Generated firmware reference</title><link rel="stylesheet" href="style.css"><main>'
            '<h1>Firmware switching reference</h1><p><a href="/">Back to trainer</a>. '
            'Generated from keymap.c; use balanced Russian, not stock ЙЦУКЕН.</p>'
            '<p><a href="#leader-sequences">Leader sequences</a> · <a href="#combos">Combos</a></p>'
            '<pre style="white-space:pre-wrap;overflow-wrap:anywhere">' +
            html.escape(source).replace('## Leader sequences', '<span id="leader-sequences"></span>## Leader sequences')
            .replace('## Combos', '<span id="combos"></span>## Combos') + '</pre></main></html>').encode()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address):
        super().__init__(address, Handler)
        self.last_seen = time.monotonic()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # Never log typed input, URL history, or browser headers.

    def allowed(self):
        port = self.server.server_address[1]
        if self.headers.get("Host") not in {f"{HOST}:{port}", f"localhost:{port}"}:
            self.send_error(403, "Loopback host only")
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{HOST}:{port}", f"http://localhost:{port}"}:
            self.send_error(403, "Same origin only")
            return False
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.send_error(403, "Same site only")
            return False
        return True

    def send_bytes(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return
        port = self.server.server_address[1]
        # localhost and 127.0.0.1 are separate origins for browser storage;
        # sending everything to one host keeps progress shared across tabs.
        if self.headers.get("Host") == f"localhost:{port}":
            self.send_response(301)
            self.send_header("Location", f"http://{HOST}:{port}{self.path}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        path = urlsplit(self.path).path
        if path == "/health":
            self.send_bytes(json.dumps({"app": IDENTITY, "root": str(ROOT)}).encode(), "application/json")
            return
        if path == "/reference.html":
            self.send_bytes(reference_html(), "text/html; charset=utf-8")
            return
        name = path.removeprefix("/") or "index.html"
        if name not in FILES:
            self.send_error(404)
            return
        try:
            data = (ASSETS / name).read_bytes()
        except OSError:
            self.send_error(404)
            return
        mime = "text/javascript" if name.endswith('.mjs') else mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.send_bytes(data, mime + ("; charset=utf-8" if mime.startswith('text/') else ""))

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/heartbeat" or self.headers.get("Content-Length", "0") != "0":
            self.send_error(400)
            return
        self.server.last_seen = time.monotonic()
        self.send_bytes(b"{}", "application/json")


def serve(port=PORT, idle=IDLE_SECONDS):
    server = Server((HOST, port))
    if idle:
        def watch():
            while True:
                time.sleep(min(5, idle))
                if time.monotonic() - server.last_seen > idle:
                    server.shutdown()
                    return
        threading.Thread(target=watch, daemon=True).start()
    print(f"Cantor trainer: http://{HOST}:{server.server_address[1]}/", flush=True)
    try:
        server.serve_forever(poll_interval=.2)
    finally:
        server.server_close()


def health(port=PORT):
    conn = http.client.HTTPConnection(HOST, port, timeout=1)
    try:
        conn.request('GET', '/health')
        response = conn.getresponse()
        if response.status != 200:
            return None
        value = json.loads(response.read(8192))
        return value if isinstance(value, dict) and value.get('app') == IDENTITY else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def data_home():
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'cantor-ru-trainer'


def browser_command(url):
    browser = next((shutil.which(name) for name in ['chromium', 'chromium-browser', 'google-chrome'] if shutil.which(name)), None)
    if browser:
        return [browser, f'--user-data-dir={data_home() / "browser"}', f'--app={url}', '--no-first-run', '--no-default-browser-check']
    firefox = shutil.which('firefox')
    if firefox:
        print('Chromium not found; opening a normal Firefox window instead.', flush=True)
        return [firefox, '--new-window', url]
    raise RuntimeError('Install Chromium or Firefox before launching the trainer.')


def launch(port=PORT):
    url = f'http://{HOST}:{port}/'
    command = browser_command(url)
    running = health(port)
    if running and running.get('root') != str(ROOT):
        raise RuntimeError('A trainer from another checkout is running. Close its windows and wait 90 seconds, then relaunch.')
    child = None
    if not running:
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--serve', '--port', str(port)],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        for _ in range(40):
            running = health(port)
            if running:
                break
            if child.poll() is not None:
                raise RuntimeError(f'Cannot start trainer at {url}. The port may be occupied; no existing process was stopped.')
            time.sleep(.1)
        if not running:
            child.terminate()
            raise RuntimeError('Trainer startup timed out.')
    if running.get('root') != str(ROOT):
        if child and child.poll() is None:
            child.terminate()
        raise RuntimeError('Another checkout claimed the trainer port during startup. No browser was opened.')
    # Refresh the grace period when reusing an existing server.
    conn = http.client.HTTPConnection(HOST, port, timeout=2)
    try:
        conn.request('POST', '/heartbeat', body=b'')
        conn.getresponse().read()
    finally:
        conn.close()
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        if child:
            child.terminate()
        raise
    print(f'Opened {url} · server stops after {IDLE_SECONDS}s without a page heartbeat.')


def desktop_quote(value):
    # Desktop Exec uses its own quoting, not shell quoting; percent is a field marker.
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%') + '"'


def install_desktop():
    directory = Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'applications'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'cantor-ru-trainer.desktop'
    if path.exists() and 'X-Cantor-Trainer=true' not in path.read_text():
        raise RuntimeError(f'Refusing to overwrite an unrelated desktop entry: {path}')
    content = ('[Desktop Entry]\nType=Application\nName=Cantor Russian Words\n'
               'Comment=Offline balanced Russian word practice\n'
               f'Exec={desktop_quote(sys.executable)} {desktop_quote(Path(__file__).resolve())}\n'
               f'Icon={ASSETS / "icon.svg"}\nTerminal=false\nCategories=Education;\nX-Cantor-Trainer=true\n')
    path.write_text(content)
    print(f'Installed launcher: {path}')
    print('Open “Cantor Russian Words” from the application menu. No server starts until you open it.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serve', action='store_true', help='Run loopback server without opening a browser')
    parser.add_argument('--install-desktop', action='store_true', help='Install this checkout’s per-user application menu entry')
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--idle-seconds', type=float, default=IDLE_SECONDS, help='Server idle timeout; 0 disables for tests')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.idle_seconds < 0:
        parser.error('Invalid port or idle timeout')
    try:
        if args.install_desktop:
            install_desktop()
        elif args.serve:
            serve(args.port, args.idle_seconds)
        else:
            launch(args.port)
    except (OSError, RuntimeError) as error:
        print(f'Cantor trainer: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
