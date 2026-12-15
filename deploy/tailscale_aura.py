"""Linux user services for the two Aura apps behind private Tailscale Serve."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection

ROOT = Path(__file__).resolve().parent.parent
PORTS = {"erp": (8001, 8443), "design": (5050, 9443)}


def application():
    service = os.environ["AURA_SERVICE"]
    host = os.environ["AURA_TAIL_HOST"]
    if service == "erp":
        from deploy.design_link import install
        sys.path.insert(0, os.environ["AURAERP_DIR"])
        import core
        from sales import create_app
        install(core, f"https://{host}:9443")
        serve = create_app()
    else:
        os.environ["AURA_HTTPS"] = "1"
        from app import app as serve
        serve.config["TRUSTED_HOSTS"] = [host, "localhost", "127.0.0.1"]
        from security import DesignSessions
        if not isinstance(serve.session_interface, DesignSessions):
            raise RuntimeError("Install matching security.py")

    def private(env, start):
        if (service == "design"
                and env.get("REMOTE_ADDR") in ("127.0.0.1", "::1")
                and env.get("HTTP_HOST", "").lower() in ("localhost:5050", "127.0.0.1:5050")
                and env.get("wsgi.url_scheme") == "http"
                and not any(k.startswith(("HTTP_X_FORWARDED_", "HTTP_TAILSCALE_"))
                            or k in ("HTTP_FORWARDED", "HTTP_X_REAL_IP") for k in env)):
            env["aura.local_design"] = True
            return serve(env, start)
        if (env.get("HTTP_HOST", "").lower() != f"{host}:{PORTS[service][1]}"
                or env.get("HTTP_X_FORWARDED_PROTO") != "https"):
            start("400 Bad Request", [("Content-Type", "text/plain")])
            return [b"Use the private Tailscale HTTPS address"]
        env["wsgi.url_scheme"] = "https"
        return serve(env, start)

    return private


def unit(service, host, erp, db):
    return f"""[Unit]
Description=Aura {service} via private Tailscale Serve
After=network.target

[Service]
WorkingDirectory={ROOT}
Environment="AURA_SERVICE={service}"
Environment="AURA_TAIL_HOST={host}"
Environment="AURAERP_DIR={erp}"
Environment="AURA_DB={db}"
ExecStart="{ROOT}/.venv/bin/python" -m gunicorn --bind 127.0.0.1:{PORTS[service][0]} --workers 1 --timeout 90 --umask 0077 "deploy.tailscale_aura:application()"
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
UMask=0077

[Install]
WantedBy=default.target
"""


def setup():
    if os.geteuid() == 0:
        raise SystemExit("Run as your normal Linux user without sudo.")
    erp = Path(os.getenv("AURAERP_DIR", Path.home() / "Documents/Auraerp")).resolve()
    db = Path(os.getenv("AURA_DB", ROOT / "aura_design.db")).resolve()
    for path in (ROOT, erp, db):
        if re.search(r'[%$"\\\n\r]', str(path)):
            raise SystemExit(f"Unsupported systemd path: {path}")
    for path in (erp / "sales.py", erp / "aura.db", ROOT / "app.py",
                 ROOT / ".venv/bin/python", ROOT / "deploy/design_link.py", db):
        if not path.is_file():
            raise SystemExit(f"Missing {path}. Check your installation before continuing.")
    if db.samefile(erp / "aura.db"):
        raise SystemExit("Each application needs its own database.")
    ts = shutil.which("tailscale")
    if not ts:
        raise SystemExit("Install Tailscale and sign in first.")
    status = json.loads(subprocess.check_output([ts, "status", "--json"]))
    host = status["Self"]["DNSName"].rstrip(".").lower()
    if status["BackendState"] != "Running" or not re.fullmatch(r"[a-z0-9.-]+\.ts\.net", host):
        raise SystemExit("Connect to Tailscale and enable MagicDNS first.")
    config = json.loads(subprocess.check_output([ts, "serve", "status", "--json"])) or {}
    for local, public in PORTS.values():
        if str(public) in (config.get("TCP") or {}) or (config.get("AllowFunnel") or {}).get(f"{host}:{public}"):
            raise SystemExit(f"Tailscale port {public} already configured. Inspect tailscale serve status.")
        with socket.socket() as sock:
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("127.0.0.1", local))
            except OSError:
                raise SystemExit(f"Stop the existing launcher on port {local} first.")
    folder = Path.home() / ".config/systemd/user"
    folder.mkdir(parents=True, exist_ok=True)
    names = [f"aura-{s}.service" for s in PORTS]
    for name in names:
        file = folder / name
        if file.is_symlink() or (file.exists() and "via private Tailscale Serve" not in file.read_text()):
            raise SystemExit(f"Existing service: {file}")
    for service in PORTS:
        (folder / f"aura-{service}.service").write_text(unit(service, host, erp, db))
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", *names], check=True)
    for service, (local, public) in PORTS.items():
        for _ in range(30):
            conn = HTTPConnection("127.0.0.1", local, timeout=2)
            try:
                conn.request("GET", "/login", headers={"Host": f"{host}:{public}", "X-Forwarded-Proto": "https"})
                response = conn.getresponse()
                marker = b"Aura Furniture" if service == "erp" else b"Aura Design"
                if response.status == 200 and marker in response.read(16384):
                    break
            except OSError:
                pass
            finally:
                conn.close()
            time.sleep(1)
        else:
            raise SystemExit(f"Check journalctl --user -u aura-{service} -n 30")
    for service, (local, public) in PORTS.items():
        subprocess.run(["sudo", ts, "serve", "--bg", f"--https={public}", f"http://127.0.0.1:{local}"], check=True)
        print(f"Aura {service}: https://{host}:{public}/", flush=True)


if __name__ == "__main__":
    setup()
