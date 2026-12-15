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
