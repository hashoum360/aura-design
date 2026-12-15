import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tailscale_aura as ts


class BackgroundTests(unittest.TestCase):
    def test_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            root = home / "Documents/aura-design"
            erp = home / "Documents/Auraerp"
            for path in (erp/"sales.py", erp/"aura.db", root/"app.py", root/"aura_design.db",
                         root/".venv/bin/python", root/"deploy/design_link.py"):
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
            with (patch.object(ts, "ROOT", root), patch.object(Path, "home", return_value=home),
                  patch.dict(ts.os.environ, {}, clear=True), patch("os.geteuid", return_value=1000),
                  patch("shutil.which", return_value="/usr/bin/tailscale"),
                  patch("subprocess.check_output") as output, patch("subprocess.run") as run,
                  patch("socket.socket"), patch.object(ts, "HTTPConnection") as http):
                status = '{"Self":{"DNSName":"mint.tail.ts.net."},"BackendState":"Running"}'
                output.side_effect = [status, '{"TCP":{"8443":{}}}', status, '{}']
                with self.assertRaisesRegex(SystemExit, "already configured"):
                    ts.setup()
                run.assert_not_called()
                response = http.return_value.getresponse.return_value
                response.status = 200
                response.read.side_effect = [b"Aura Furniture", b"Aura Design"]
                ts.setup()
                for service, (local, public) in ts.PORTS.items():
                    unit = (home / f".config/systemd/user/aura-{service}.service").read_text()
                    self.assertIn(f"127.0.0.1:{local}", unit)
                    self.assertIn("mint.tail.ts.net", unit)
                    run.assert_any_call(["sudo", "/usr/bin/tailscale", "serve", "--bg",
                                         f"--https={public}", f"http://127.0.0.1:{local}"], check=True)
