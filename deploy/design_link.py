"""Optional sidebar integration for the pinned AuraERP navigation API."""
import os
import re
import sys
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


def main():
    import argparse
    import sqlite3
    from wsgiref.simple_server import make_server

    parser = argparse.ArgumentParser(description="Start the local AuraERP server with a Design shortcut")
    parser.add_argument("--erp-dir", default=os.getenv("AURAERP_DIR"),
                        help="Trusted AuraERP installation containing core.py and sales.py")
    parser.add_argument("--port", type=int, default=os.getenv("PORT", "8000"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535")
    folder = erp_root(args.erp_dir)
    if not (folder / "aura.db").is_file():
        raise SystemExit(f"قاعدة بيانات AuraERP غير موجودة: {folder / 'aura.db'}")
    sys.path.insert(0, str(folder))
    import core
    from sales import create_app

    try:
        install(core, os.getenv("AURA_DESIGN_URL", "http://localhost:5050"))
        app = create_app()
    except (ValueError, sqlite3.Error) as exc:
        raise SystemExit(f"AuraERP ({folder}): {exc}") from exc
    try:
        server = make_server("127.0.0.1", args.port, app, server_class=core.ThreadingWSGIServer,
                             handler_class=core.AuraRequestHandler)
    except OSError as exc:
        raise SystemExit(f"تعذر تشغيل الخادم على المنفذ {args.port}. "
                         f"Try --port {8001 if args.port != 8001 else 8002}. {exc}") from exc
    with server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
