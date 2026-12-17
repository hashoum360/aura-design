# Linux Mint data separation

Run deploy/aura_preflight.py as the desktop user. It checks the expected
paths, cached Git references, service working directories and selected timer
states. It opens SQLite sources in read-only mode and uses temporary private
copies for integrity, foreign key, reporting schema and linked backup checks.
It does not certify the active ERP database path or authorize a cutover.
Check the deployed code for overrides. Temporary copies are unencrypted.

## Cutover plan after review

1. Verify a fresh independent restore and preserve local code, service
   overrides and the standalone Git history. Compare source files to a
   separate clean checkout. Do not pull over the live directory. The ERP
   upstream tree tracks aura.db and aura-desktop.log. Remove tracked runtime
   artifacts in a separate reviewed change before switching live checkouts.
   Review historic exposure and permissions separately.
2. Verify the real writer paths and all readers including the desktop launcher,
   CLI migrations, hourly vault, refresh.py and the independent ERP backup.
   Plan a maintenance window. Stop writers and overlapping jobs, record
   initial unit states, and confirm no other process holds a database.
3. Make fresh SQLite backups into new private directories under
   Documents/AuraData/{ERP,Design}. Never promote the earlier rehearsal.
   Refuse existing targets and sidecars. Recheck contents, integrity and
   foreign keys. Preserve offline originals outside the checkout.
4. Design supports AURA_DB. ERP currently has relative-path consumers.
   Validate each consumer against one canonical file per app before cutover.
   Do not mix live SQLite paths with independent copies or use hard links.
   Keep Metabase H2 and reporting snapshots separate. Verify attachment
   directories and logs before moving those in a later change.
5. Keep user writes blocked during smoke tests. Confirm app login and actual
   database identity, refresh reporting, both backup destinations and restore
   checks, then restore timer states and admit writes. Before accepting writes,
   rollback can restore original configuration and files. After writes resume,
   preserve the new data and reconcile it before any rollback.
