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

For a browser-only local installation, start Design normally on port 5050. From the existing migrated ERP folder, start the optional launcher instead of sales.py with

```sh
python /absolute/path/to/aura-design/deploy/design_link.py
```

Open http://127.0.0.1:8000 in a browser. The launcher uses http://localhost:5050 for Design so the apps use separate cookie hosts. Override AURA_DESIGN_URL with an HTTPS origin for a remote Design instance. Leave it empty to hide the link. The launcher uses the pinned ERP navigation API and binds only to loopback. The original desktop shortcut remains unchanged.

The launcher also works from deploy/ when aura-design and auraerp are sibling folders. For other locations, run `python design_link.py --erp-dir "/path/to/auraerp"` or set AURAERP_DIR. Use only a trusted installation with a migrated aura.db. An explicit path takes precedence over the current folder. If port 8000 is occupied, append `--port 8001`. Keep the terminal open and visit the printed URL. Stop with Ctrl+C.
