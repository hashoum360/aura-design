import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import design_link


class LauncherTests(unittest.TestCase):
    def test_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            script = root / "aura-design/deploy/design_link.py"
            sibling = root / "auraerp"
            other = root / "custom ERP"
            for folder in (sibling, other):
                folder.mkdir()
                for name in ("core.py", "sales.py", "migrate_runtime_schema.py"):
                    (folder / name).touch()
            with patch.object(design_link, "__file__", str(script)), patch.object(Path, "cwd", return_value=root):
                self.assertEqual(design_link.erp_root(None), sibling)
                self.assertEqual(design_link.erp_root(str(other)), other)
                with self.assertRaises(SystemExit):
                    design_link.erp_root(str(root / "missing"))
            with patch.object(Path, "cwd", return_value=other):
                self.assertEqual(design_link.erp_root(None), other)


class DesignServiceTests(unittest.TestCase):
    def test_external_and_disabled(self):
        with patch.object(design_link, "design_ready") as probe:
            for url in ("", "https://design.example.org", "http://localhost:6000"):
                with design_link.local_design(url, None, None):
                    pass
            probe.assert_not_called()

    def test_reuse(self):
        with patch.object(design_link, "design_ready", return_value=True), patch("subprocess.Popen") as start:
            with design_link.local_design(design_link.DEFAULT_URL, None, None):
                pass
            start.assert_not_called()

    def test_unrelated_listener(self):
        with patch.object(design_link, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"<title>Other app</title>"
            with self.assertRaisesRegex(SystemExit, "occupied"):
                design_link.design_ready()

    def test_start_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {}, clear=True):
            root = Path(tmp)
            for name in ("templates/login.html", "app.py", ".venv/bin/python", "aura.db"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).touch()
            with patch.object(design_link, "design_ready", side_effect=[False, True]), patch("subprocess.Popen") as start:
                start.return_value.poll.return_value = None
                with design_link.local_design(design_link.DEFAULT_URL, tmp, root / "aura.db"):
                    start.return_value.terminate.assert_not_called()
                start.return_value.terminate.assert_called_once()
                start.return_value.wait.assert_called_once()
                self.assertEqual(start.call_args.kwargs["cwd"], root)
            with patch.dict("os.environ", AURA_DB=str(root / "aura.db")), patch.object(design_link, "design_ready", return_value=False):
                with self.assertRaisesRegex(SystemExit, "separate"):
                    with design_link.local_design(design_link.DEFAULT_URL, tmp, root / "aura.db"):
                        pass
