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


if __name__ == "__main__":
    # Run from an existing, migrated ERP installation, leaving its files intact.
    from wsgiref.simple_server import make_server

    sys.path.insert(0, str(Path.cwd()))
    import core
    from sales import create_app

    install(core, os.getenv("AURA_DESIGN_URL", "http://localhost:5050"))
    with make_server("127.0.0.1", int(os.getenv("PORT", "8000")), create_app(),
                     server_class=core.ThreadingWSGIServer,
                     handler_class=core.AuraRequestHandler) as server:
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()
