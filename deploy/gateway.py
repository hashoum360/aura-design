"""WSGI entry points behind the isolated HTTPS proxy."""
import os
import secrets
from pathlib import Path

data = Path("/data")
host = os.environ["SITE"]
if os.environ["SERVICE"] == "erp":
    import core
    from design_link import install

    install(core, os.environ["AURA_DESIGN_URL"])

    core.BASE = data
    core.DB_PATH = data / "aura.db"
    core.BACKUP_DIR = data / "backups"
    from sales import create_app

    serve = create_app()
else:
    key = data / ".session"
    if not key.exists():
        with key.open("x") as stream:
            stream.write(secrets.token_hex(32))
    os.environ["AURA_SECRET_KEY"] = key.read_text().strip()
    if len(os.environ["AURA_SECRET_KEY"]) < 64:
        raise RuntimeError("Invalid session key")
    from app import app as serve

    serve.config["TRUSTED_HOSTS"] = [host]


def application(env, start):
    if env.get("HTTP_HOST", "").split(":")[0].lower() != host or env.get("HTTP_X_FORWARDED_PROTO") != "https":
        start("400 Bad Request", [])
        return [b"Invalid proxy request"]
    env["wsgi.url_scheme"] = "https"
    env["REMOTE_ADDR"] = env.get("HTTP_X_REAL_IP", env["REMOTE_ADDR"])
    env.pop("HTTP_X_FORWARDED_FOR", None)
    return serve(env, start)
