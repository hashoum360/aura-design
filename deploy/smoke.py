"""Run from deploy/ with Docker Compose, curl and Python 3."""
import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode

project = "auratest" + secrets.token_hex(6)
cmd = ["docker", "compose", "--env-file", "/dev/null", "-p", project, "-f", "compose.yaml"]
if os.getenv("BUILD_CA"):
    cmd += ["-f", "ca.yaml"]
os.environ.update(PRIVATE_IP="127.0.0.1", TLS_PORT="18443",
                  DESIGN_HOST="design.localhost", ERP_HOST="erp.localhost")


def dc(*args, data=None):
    return subprocess.check_output(cmd + list(args), input=data, text=True)


def login(site, password, tmp):
    url = f"https://{site}.localhost:18443/login"
    jar = tmp + "/" + site
    Path(jar).unlink(missing_ok=True)
    req = ["curl", "--noproxy", "*", "--resolve", f"{site}.localhost:18443:127.0.0.1",
           "--cacert", tmp + "/ca", "-siS", "--max-time", "12", "-c", jar, "-b", jar, url]
    page = subprocess.check_output(req, text=True)
    assert " 200 " in page.splitlines()[0], page.splitlines()[0]
    assert re.search(r"(?im)^set-cookie:.*HttpOnly", page)
    assert re.search(r"(?im)^set-cookie:.*Secure", page)
    bad = subprocess.check_output(req + ["-d", "x=1"], text=True)
    assert bad.split()[1] in ("400", "403"), bad.splitlines()[0]
    field = "_csrf_token" if site == "erp" else "csrf"
    token = re.search(f'name="{field}" value="([^"]+)"', page)[1]
    form = urlencode({field: token, "username": "admin", "password": password})
    ok = subprocess.check_output(req + ["--data-binary", "@-"], input=form, text=True)
    assert ok.split()[1] in ("302", "303"), ok.splitlines()[0]
    if site == "erp":
        menu = subprocess.check_output(req[:-1] + [url.replace("/login", "/account/password")], text=True)
        link = 'href="https://design.localhost:18443/" target="_blank" rel="noopener noreferrer"'
        assert link not in page and menu.count(link) == 1, menu.splitlines()[0]
    print(site, "HTTPS, cookies, CSRF and login passed", flush=True)


try:
    dc("build")
    passwords = {s: secrets.token_urlsafe(30) for s in ("erp", "design")}
    dc("run", "--rm", "-T", "erp", "python", "-c", Path("fixture.py").read_text(),
       data=passwords["erp"] + "\n")
    dc("run", "--rm", "-T", "design", "python", "-m", "flask", "--app", "app",
       "user", "admin", "admin", data=(passwords["design"] + "\n") * 2)
    with tempfile.TemporaryDirectory() as tmp:
        for cycle in range(3):
            dc("up", "-d", "--force-recreate", "--wait", "--wait-timeout", "90")
            if cycle != 1:
                Path(tmp, "ca").write_text(dc("exec", "-T", "proxy", "cat",
                                             "/data/caddy/pki/authorities/local/root.crt"))
            for service, pwd in passwords.items():
                login(service, pwd, tmp)
            dc("exec", "-T", "design", "python", "-c",
               "from weasyprint import HTML; assert HTML(string='دولاب Wardrobe').write_pdf().startswith(b'%PDF')")
            if cycle == 1:
                backups = {s: subprocess.check_output(cmd + ["exec", "-T", s, "python", "snapshot.py", "export"]) for s in passwords}
                dc("down", "-v")
                for s, blob in backups.items():
                    subprocess.run(cmd + ["run", "--rm", "-T", s, "python", "snapshot.py", "import"], input=blob, check=True)
                print("Database export and import passed", flush=True)
finally:
    dc("down", "-v", "--rmi", "local")
