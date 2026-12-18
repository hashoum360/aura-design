# Aura Update for the migrated Mint installation

Use the normal desktop account. Install the reviewed aura_update.py as
~/.local/bin/aura-update (mode 700). The updater expects the original
aura-local-safe ERP baseline and the Design dual-access overlay. Its own
installed upstream versions are recorded separately from Git HEAD.

- `aura-update status` checks links and baseline and prints versions offline.
- `aura-update check` downloads both main histories over GitHub SSH into
  temporary private directories. It lists changed runtime paths and refuses
  incompatible changes. It does not install or restart anything.
- `aura-update erp`, `aura-update design` and `aura-update all` repeat the check
  and prompt for APPLY before testing and installing. Only run after
  reviewing the incoming main commits. The test runs trusted Python code
  under your account against a disposable SQLite backup. It is not a sandbox.
- `aura-update rollback` reverses the last successful code operation, including
  new files, after checking for subsequent edits. It does not restore data.
- Add `--notify` to an install or rollback to request Telegram notification
  through the existing Aura Watch pairing after confirmation. It sends the
  operation and outcome only. Checks, cancellations and early refusals do
  not send messages.

Close clients and prevent writes during maintenance. The updater checks a
staged login response, rejects detected startup schema changes and validates
live service responses. It invokes the hourly backup, saves the affected
code and SQLite backups under ~/.config/aura-backup/updates/release-*, then
applies changes and restarts services. It attempts code recovery on caught
deployment failures. Power loss, failed sudo and failed systemd calls can
interrupt recovery. Keep archive directories private and monitor free space.
If interrupted, check service status and recovery files before retrying.

Supported changes are regular top-level Python files, VERSION and selected
assets and templates in existing directories. Dependencies, deployment
scripts, security.py, database artifacts, schema migrations and upstream
deletions require review. Do not use git pull, checkout or reset in these
live trees. The updater records releases outside Git and does not push.
Watch and Vault scripts remain separately managed.

Use `aura-update sync` after reviewing a metadata-only change. It checks both
main branches again and records revisions only if neither app needs runtime
edits. It keeps the rollback pointer and never restarts services. The root
.gitignore must already match upstream exactly when changed. Missing,
different or linked files require manual review. Check remains read-only.
