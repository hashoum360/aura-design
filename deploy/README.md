# Private VPS pilot

This stack runs two independent applications behind Caddy. Only TLS on loopback port 8443 is published. Each Gunicorn process uses its own internal network and SQLite volume. Use one replica per database. Running this stack does not synchronize desktop data. The ERP repository stays unchanged.

## Local verification

Use a clean checkout of this branch and a separate authorized checkout of AuraERP at f907c7e8b94fa1080672d79284998ffc9a885e85. From deploy/ on Linux with Docker Engine 28+, Compose v2, curl, Git and Python 3 run

```sh
sh prepare.sh /absolute/path/to/auraerp
python3 smoke.py
```

The script stages committed sources only. Use a fresh checkout for upgrades. Keep sources/ private and never commit it. If a corporate proxy requires a custom CA, set BUILD_CA to an absolute path to a trusted public certificate bundle for smoke.py. For manual builds use docker compose -f compose.yaml -f ca.yaml build with BUILD_CA set. No CA private key is needed.

Tests use a random Compose project on 127.0.0.1 port 18443, disposable passwords and a partial ERP schema for authentication only. They remove their own volumes and images. Never use fixture.py for business data. Tests do not validate financial operations, capacity or an actual production migration.

## Private installation

Use a patched VPS, key-only SSH, a firewall denying public application access and a private VPN with MFA and device access controls. Keep the default loopback address for SSH forwarding or set PRIVATE_IP in .env to the VPN interface IPv4 address. Set ERP_HOST and DESIGN_HOST to distinct lowercase private DNS names pointing to that address, without schemes or ports. Never bind to all interfaces. Use a dedicated Compose project name such as COMPOSE_PROJECT_NAME=auraoffice in .env and retain it across upgrades.

Prepare sources as above and run the following from deploy/. Use only trusted, consistent backups. Migrate an offline copy of ERP following its DEPLOYMENT.md and validate admin access and payment mappings before import. A missing or incompatible ERP database blocks startup. For an existing Design installation, import a verified current Design snapshot instead of creating a new owner.

```sh
docker compose build
docker compose run --rm -T erp python snapshot.py import < /secure/erp.db
# For a new Design installation only
docker compose run --rm design python -m flask --app app user owner admin
# For an existing installation instead
# docker compose run --rm -T design python snapshot.py import < /secure/design.db
docker compose up -d --wait
docker compose exec -T proxy cat /data/caddy/pki/authorities/local/root.crt > aura-root.crt
```

Verify the CA fingerprint over trusted SSH and trust the public certificate only in managed client profiles. Protect the certs volume like a signing key. Never copy its private keys to clients. Default URLs are https://design.localhost:8443 and https://erp.localhost:8443 on the host. Use the private DNS names for remote clients. Never bypass certificate validation.

## Backup and recovery

With restricted permissions (umask 077) export each database to a new protected file. Verify the exit status before retaining it. For example

```sh
umask 077
set -eC
stamp=$(date -u +%Y%m%dT%H%M%SZ)
docker compose exec -T design python snapshot.py export > "/secure/design-$stamp.db"
docker compose exec -T erp python snapshot.py export > "/secure/erp-$stamp.db"
```

These are plaintext database snapshots. Before using live data, schedule encrypted off-host copies, monitor failures and disk space, and rehearse recovery. Import into a fresh project with empty volumes using the commands above. Imports validate SQLite integrity and clear sessions. Archive other external files separately. New proxy volumes issue a new root certificate. Retain the old volumes and previous images for rollback. Stop writes before switching projects. Never run down -v against business volumes.

Before rollout review dependency advisories and image updates, confirm backup recovery and test both apps with representative non-production data and expected concurrency. Keep access private.

## Open Design from the ERP sidebar

After signing in, select **التصميم والتكلفة Aura Design ↗**. The new tab opens the Design home page or its own sign-in form. The link contains no customer information, login token or return URL. ERP access grants no Design permissions.

Compose builds the link from DESIGN_HOST and TLS_PORT. Use the browser-visible DNS name and published port. Existing installations can rebuild with `docker compose up -d --build --wait` after refreshing the deployment files and backing up the databases. Use the same Compose project and volumes. The ERP checkout itself stays unchanged.

### One-command local startup for Linux Mint

Keep a backup before upgrading either application. Use your existing migrated ERP installation and a trusted Design checkout with dependencies installed. Stop the previous ERP launcher before switching. From the aura-design folder run

```sh
python3 deploy/design_link.py --erp-dir "/absolute/path/to/auraerp"
```

Omit --erp-dir when the projects are sibling directories named aura-design and auraerp. You can also set AURAERP_DIR. If the launcher was downloaded separately, supply --design-dir or AURA_DESIGN_DIR pointing to the folder containing app.py. The launcher prefers Design's .venv Python and otherwise uses its own interpreter. Set AURA_DB to the existing Design database if you use a custom path. Never point it to the ERP database.

The launcher checks the Design sign-in page at http://localhost:5050, starts Design if needed, then opens http://127.0.0.1:8000. Keep the terminal open. Ctrl+C stops ERP and only the Design process started by this launcher. Use --no-browser to skip opening the browser or --port 8001 for another ERP port. Restart the launcher if its Design process exits unexpectedly.

Setting AURA_DESIGN_URL to a remote HTTPS origin or another local port leaves that service under your management. An empty value hides the shortcut. The original ERP desktop shortcut and Docker startup are unchanged.

### Private background access on Linux Mint

Use this instead of the interactive launcher. Both user services run Gunicorn on loopback. Tailscale Serve supplies HTTPS on ports 8443 (ERP) and 9443 (Design). Cookies are scoped to the same machine hostname across ports, so use only trusted apps on this node. Restrict access to authorized devices and users in tailnet policy before enabling. Never enable Funnel. Keep the machine awake, connected and signed into Tailscale with MagicDNS and HTTPS enabled.

Back up both databases. Stop the interactive launcher. From aura-design, with the existing .venv, migrated ERP at ~/Documents/Auraerp and an initialized Design database, run

```sh
.venv/bin/python -m pip install 'gunicorn>=23,<27'
.venv/bin/python deploy/tailscale_aura.py
sudo loginctl enable-linger "$USER"
tailscale serve status
```

Use AURAERP_DIR or AURA_DB for custom paths. The setup checks for occupied ports before installation. It uses sudo for Serve configuration, which may request HTTPS approval. Use the printed HTTPS URLs even on the host. If Serve configuration fails after service installation, check the status and configure only the missing routes with the commands below. Do not overwrite unrelated routes.

```sh
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8001
sudo tailscale serve --bg --https=9443 http://127.0.0.1:5050
```

Check logs with `journalctl --user -u aura-erp -u aura-design -n 40`. Restart both with `systemctl --user restart aura-erp aura-design`. Remove the two private routes before returning their local ports to other programs.

```sh
sudo tailscale serve --https=8443 off
sudo tailscale serve --https=9443 off
systemctl --user disable --now aura-erp aura-design
```

Lingering affects all user services. Disable it only if you enabled it solely for Aura and no longer need it. Encrypted home folders may require login after reboot.

### Dual access for the existing system-wide services

With the single-worker Design service on 127.0.0.1:5050, open http://localhost:5050 locally or the private Tailscale HTTPS URL on port 9443 remotely. Keep the loopback bind. The local HTTP cookie is host-only, HttpOnly and SameSite Strict. Tailscale cookies retain Secure. Both routes use the same data. Local logins are held in worker memory and expire at restart. One local login per account is supported. Keep the same local hostname when signing in.

For the Linux Mint installation with the existing ERP shortcut, run install_dual.py from an extracted release against the installed folders. It verifies the previous Design files and saves the originals beside the Design project before updating security.py, deploy/tailscale_aura.py and ERP static/aura-preferences.js. Restart only the Design service. Hard-refresh the ERP page to reload the script. The shortcut switches to localhost for loopback HTTP pages and keeps its configured Tailscale URL for remote pages. ERP updates replacing the static file may require reinstalling the shortcut. To roll back, copy the three originals from the printed backup folder to those paths and restart Design.
