import hashlib
import os
import secrets
from datetime import timedelta

import click
from flask.sessions import SecureCookieSessionInterface
from flask import abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


def local_request():
    return request.environ.get("aura.local_design") is True


class DesignSessions(SecureCookieSessionInterface):
    def get_cookie_secure(self, app):
        return False if local_request() else super().get_cookie_secure(app)

    def get_cookie_name(self, app):
        return "aura_design_local" if local_request() else super().get_cookie_name(app)


def install(app, connect, language):
    app.session_interface = DesignSessions()
    # One local login per account in the single-worker Serve deployment.
    # Credential changes invalidate the mapping even across CLI processes.
    local_tokens = {}

    def local_identity(row):
        return hashlib.sha256(row["digest"].encode()).digest()

    app.config.update(
        SECRET_KEY=os.environ.get("AURA_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_NAME="aura_design_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.getenv("AURA_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAX_CONTENT_LENGTH=128 * 1024,
        TRUSTED_HOSTS=["localhost", "127.0.0.1"],
    )

    @app.cli.command("user")
    @click.argument("username")
    @click.argument("role", type=click.Choice(["admin", "editor", "viewer"]))
    @click.password_option()
    def user(username, role, password):
        """Create or reset a local account and revoke its sessions."""
        if len(password) < 12 or not username.strip():
            raise click.UsageError(
                "Use a nonempty username and 12+ password characters."
            )
        with connect() as c:
            c.execute(
                """INSERT INTO users(username,role,digest) VALUES(?,?,?)
                         ON CONFLICT(username) DO UPDATE SET role=excluded.role,
                         digest=excluded.digest,token=NULL""",
                (username.strip(), role, generate_password_hash(password)),
            )

    @app.before_request
    def protect():
        if (
            request.endpoint == "rules_page"
            and request.mimetype == "multipart/form-data"
            and session.get("token")
        ):
            request.max_content_length = 10 * 1024**2
            request.max_form_memory_size = 2 * 1024**2
        if session.get("local_design", False) != local_request():
            session.clear()
        if local_request():
            session["local_design"] = True
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(32)
        if request.method == "POST" and not secrets.compare_digest(
            request.form.get("csrf", "").encode(), session["csrf"].encode()
        ):
            abort(400, "رمز غير صالح / Invalid CSRF token")
        if request.endpoint == "static" and request.view_args.get("filename") in {
            "ui.css",
            "arabic.woff2",
            "latin.woff2",
        }:
            return
        if request.endpoint in ("login", None):
            return
        with connect() as c:
            if local_request():
                row = c.execute(
                    "SELECT username,role,digest FROM users WHERE username=?",
                    (session.get("local_username"),),
                ).fetchone()
                g.user = None
                if row and local_tokens.get(row["username"]) == (
                    session.get("token"),
                    local_identity(row),
                ):
                    g.user = {"username": row["username"], "role": row["role"]}
            else:
                g.user = c.execute(
                    "SELECT username,role FROM users WHERE token=?",
                    (session.get("token"),),
                ).fetchone()
        if not g.user:
            return redirect(url_for("login", lang=language()))
        if request.method == "POST" and request.endpoint != "logout":
            if g.user["role"] == "viewer" or (
                request.endpoint == "lookup"
                and request.form.get("code")
                and g.user["role"] != "admin"
            ):
                abort(403, "غير مصرح / Permission denied")

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'"
        )
        return response

    @app.route("/login", methods=["GET", "POST"])
    def login():
        lang = language()
        if request.method == "POST":
            with connect() as c:
                row = c.execute(
                    "SELECT * FROM users WHERE username=?",
                    (request.form["username"].strip(),),
                ).fetchone()
                if row and check_password_hash(row["digest"], request.form["password"]):
                    session.clear()
                    session.permanent = True
                    session["token"] = secrets.token_hex(32)
                    session["csrf"] = secrets.token_hex(32)
                    if local_request():
                        session["local_design"] = True
                        session["local_username"] = row["username"]
                        local_tokens[row["username"]] = (
                            session["token"],
                            local_identity(row),
                        )
                    elif not c.execute(
                        "UPDATE users SET token=? WHERE username=? AND digest=?",
                        (session["token"], row["username"], row["digest"]),
                    ).rowcount:
                        abort(403)
                    return redirect(url_for("index", lang=lang))
        return render_template(
            "login.html", lang=lang, ar=lang == "ar", failed=request.method == "POST"
        )

    @app.post("/logout")
    def logout():
        if local_request():
            local_tokens.pop(session["local_username"], None)
        else:
            with connect() as c:
                c.execute(
                    "UPDATE users SET token=NULL WHERE token=?", (session["token"],)
                )
        session.clear()
        return redirect(url_for("login", lang=language()))
