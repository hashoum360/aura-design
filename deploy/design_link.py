"""Optional sidebar integration for the pinned AuraERP navigation API."""
import os
import re
import sys
import signal
import subprocess
import time
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import urlsplit


def install(core, url):
    if not url:
        return
    if not re.fullmatch(r'https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/?', url):
        raise ValueError("Expected the Aura Design origin only")
    parsed = urlsplit(url)
    if (parsed.port == 0 or not parsed.hostname or
            (parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1"))):
        raise ValueError("Use HTTPS outside localhost")
    original = core._navigation
    link = (
        f'<a class="nav-link mod-prod" href="{url.rstrip("/")}/" target="_blank" '
        'rel="noopener noreferrer" title="فتح Aura Design في تبويب جديد">'
        '<span class="nav-icon" aria-hidden="true">↗</span>'
        '<span>التصميم والتكلفة <bdi>Aura Design</bdi></span></a>'
    )

    def navigation(role, active):
        theme, links = original(role, active)
        return theme, links + link

    core._navigation = navigation


def erp_root(directory):
    if directory:
        candidates = [Path(directory).expanduser()]
    else:
        here = Path(__file__).resolve().parent
        candidates = [Path.cwd(), here, here.parent.parent / "auraerp"]
    for path in candidates:
        if all((path / name).is_file() for name in ("core.py", "sales.py", "migrate_runtime_schema.py")):
            return path.resolve()
    raise SystemExit("لم أجد AuraERP. حدّد مجلده باستخدام --erp-dir. "
                     "Example: python design_link.py --erp-dir ../auraerp")


DEFAULT_URL = "http://localhost:5050"


def design_ready():
    conn = HTTPConnection("127.0.0.1", 5050, timeout=1)
    try:
        conn.request("GET", "/login", headers={"Host": "localhost:5050"})
        response = conn.getresponse()
        if response.status == 200 and b"<title>Aura Design" in response.read(8192):
            return True
    except ConnectionRefusedError:
        return False
    except (OSError, HTTPException) as exc:
        raise SystemExit(f"Cannot verify Aura Design on port 5050: {exc}") from exc
    finally:
        conn.close()
    raise SystemExit("Port 5050 is occupied but did not return the Aura Design login page.")


@contextmanager
def local_design(url, directory, erp_db):
    if url.rstrip("/") not in (DEFAULT_URL, "http://127.0.0.1:5050"):
        # Custom deployments and disabled links are managed separately.
        yield
        return
    if design_ready():
        print("Reusing Aura Design at", url, flush=True)
        yield
        return

    root = Path(directory).expanduser().resolve()
    if not (root / "app.py").is_file() or not (root / "templates/login.html").is_file():
        raise SystemExit(f"Aura Design missing from {root}. Use --design-dir /path/to/aura-design")
    env = os.environ.copy()
    db = Path(env.get("AURA_DB", root / "aura_design.db")).expanduser().resolve()
    if db == erp_db.resolve() or (db.exists() and db.samefile(erp_db)):
        raise SystemExit("AURA_DB must be separate from the AuraERP database.")
    env["AURA_DB"] = str(db)
    python = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        python = sys.executable
    print(f"Starting Aura Design using {python} in {root}", flush=True)
    try:
        child = subprocess.Popen([str(python), "app.py"], cwd=root, env=env)
    except OSError as exc:
        raise SystemExit(f"Cannot start Aura Design: {exc}") from exc
    try:
        deadline = time.monotonic() + 40
        while True:
            if child.poll() is not None:
                raise SystemExit(f"Aura Design exited ({child.returncode}). Check the error above and requirements.txt in {root}.")
            if design_ready():
                break
            if time.monotonic() >= deadline:
                raise SystemExit("Timed out waiting for Aura Design on port 5050.")
            time.sleep(0.2)
        print("Aura Design ready at", url, flush=True)
        yield
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    import argparse
    import sqlite3
    from wsgiref.simple_server import make_server

    parser = argparse.ArgumentParser(description="Start the local AuraERP server with a Design shortcut")
    parser.add_argument("--erp-dir", default=os.getenv("AURAERP_DIR"),
                        help="Trusted AuraERP installation containing core.py and sales.py")
    parser.add_argument("--port", type=int, default=os.getenv("PORT", "8000"))
    parser.add_argument("--design-dir", default=os.getenv("AURA_DESIGN_DIR") or Path(__file__).resolve().parent.parent,
                        help="Trusted Aura Design folder containing app.py")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = os.getenv("AURA_DESIGN_URL", DEFAULT_URL)
    if args.port == 5050 and url.rstrip("/") in (DEFAULT_URL, "http://127.0.0.1:5050"):
        parser.error("Port 5050 is reserved for Design. Use --port 8000 for ERP.")
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535")
    folder = erp_root(args.erp_dir)
    if not (folder / "aura.db").is_file():
        raise SystemExit(f"قاعدة بيانات AuraERP غير موجودة: {folder / 'aura.db'}")
    sys.path.insert(0, str(folder))
    import core
    from sales import create_app

    try:
        install(core, url)
        app = create_app()
    except (ValueError, sqlite3.Error) as exc:
        raise SystemExit(f"AuraERP ({folder}): {exc}") from exc
    try:
        server = make_server("127.0.0.1", args.port, app, server_class=core.ThreadingWSGIServer,
                             handler_class=core.AuraRequestHandler)
    except OSError as exc:
        raise SystemExit(f"تعذر تشغيل الخادم على المنفذ {args.port}. "
                         f"Try --port {8001 if args.port != 8001 else 8002}. {exc}") from exc
    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        with server, local_design(url, args.design_dir, folder / "aura.db"):
            address = f"http://127.0.0.1:{server.server_port}"
            print(f"Open {address} — Ctrl+C to stop", flush=True)
            if not args.no_browser:
                import webbrowser
                from threading import Thread
                Thread(target=webbrowser.open, args=(address,), daemon=True).start()
            server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
