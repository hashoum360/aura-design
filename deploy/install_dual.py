"""Apply a reviewed dual-access release to the existing Linux Mint installation."""
import argparse
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
BEFORE = {
    "security.py": "d91ae82245781b76cca465b1c8e5caa7ceb117c76919fd63690d993849d3ddec",
    "deploy/tailscale_aura.py": "690d6704f565014c87fdacef17ae1b16b42dfbe86efebb3e9225766c6477e86f",
}


def install(design, erp):
    updates = {}
    for name, digest in BEFORE.items():
        path = design / name
        old = path.read_bytes()
        new = (SOURCE / name).read_bytes()
        compile(new, name, "exec")
        if old != new:
            if hashlib.sha256(old).hexdigest() != digest:
                raise SystemExit(f"Unexpected local edits or version in {path}. No files changed.")
            updates[path] = new
    preferences = erp / "static/aura-preferences.js"
    script = preferences.read_bytes()
    if b"// Aura Design local shortcut v1" not in script:
        updates[preferences] = script + (SOURCE / "deploy/local_design_link.js").read_bytes()
    if not updates:
        print("Already installed")
        return
    backup = Path(tempfile.mkdtemp(prefix="aura-before-dual-", dir=design.parent))
    print("Backup folder:", backup)
    for path in updates:
        if path.is_symlink():
            raise SystemExit(f"Refusing to replace symlink {path}")
        shutil.copy2(path, backup / path.name)
    for path, data in updates.items():
        with tempfile.TemporaryDirectory(dir=path.parent) as stage:
            new = Path(stage) / path.name
            new.write_bytes(data)
            shutil.copymode(path, new)
            os.replace(new, path)
    print("Restart aura-design.service and hard-refresh AuraERP.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--design", type=Path, default=Path.home() / "Documents/aura-design")
    parser.add_argument("--erp", type=Path, default=Path.home() / "Documents/Auraerp")
    args = parser.parse_args()
    install(args.design.resolve(), args.erp.resolve())
