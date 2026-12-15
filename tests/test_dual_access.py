import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.test import Client
from werkzeug.wrappers import Response

import app as site
from deploy.tailscale_aura import application


class DualAccess(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enter = patch.object(site, "DB", Path(folder.name) / "test.db")
        self.enter.start()
        self.addCleanup(self.enter.stop)
        site.init()
        self.password = "Temporary-Only-2026"
        self.reset_user()
        config = patch.dict(site.app.config, SESSION_COOKIE_SECURE=True)
        config.start()
        self.addCleanup(config.stop)
        with patch.dict(
            os.environ, AURA_SERVICE="design", AURA_TAIL_HOST="mint.tail.ts.net"
        ):
            self.client = Client(application(), Response)
        self.local = dict(
            base_url="http://localhost:5050",
            environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
        )
        self.remote = dict(
            base_url="https://mint.tail.ts.net:9443",
            headers={"X-Forwarded-Proto": "https"},
        )

    def reset_user(self):
        result = site.app.test_cli_runner().invoke(
            args=["user", "owner", "admin"], input=(self.password + "\n") * 2
        )
        self.assertEqual(result.exit_code, 0)

    def login(self, route):
        page = self.client.get("/login", **route)
        self.assertEqual(page.status_code, 200)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        response = self.client.post(
            "/login",
            data=dict(username="owner", password=self.password, csrf=csrf),
            **route
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            "; Secure" in response.headers["Set-Cookie"], route is self.remote
        )

    def test_independent_sessions(self):
        self.login(self.remote)
        self.login(self.local)
        for route in (self.remote, self.local):
            page = self.client.get("/", **route)
            self.assertEqual(page.status_code, 200)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        self.assertEqual(
            self.client.post("/logout", data={"csrf": csrf}, **self.local).status_code,
            302,
        )
        self.assertEqual(self.client.get("/", **self.local).status_code, 302)
        self.assertEqual(self.client.get("/", **self.remote).status_code, 200)
        self.login(self.local)
        self.reset_user()
        for route in (self.local, self.remote):
            self.assertEqual(self.client.get("/", **route).status_code, 302)

    def test_boundaries(self):
        for route in (
            dict(self.local, headers={"X-Forwarded-For": "127.0.0.1"}),
            dict(self.local, environ_overrides={"REMOTE_ADDR": "192.0.2.5"}),
            dict(self.local, base_url="http://other.invalid:5050"),
            dict(self.remote, headers={}),
        ):
            self.assertEqual(self.client.get("/login", **route).status_code, 400)
        self.login(self.remote)
        cookie = self.client.get_cookie(
            "aura_design_session", domain="mint.tail.ts.net"
        )
        self.client.set_cookie("aura_design_local", cookie.value)
        self.assertEqual(self.client.get("/", **self.local).status_code, 302)
