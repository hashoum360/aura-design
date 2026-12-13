# v0.4.1-rc.1

[Implementation 7fa5eab](https://github.com/hashoum360/aura-design/commit/7fa5eabd62d7d2748c79295e8421e9ffb47812a9) · [Actions run 49171953517](https://github.com/hashoum360/aura-design/actions/runs/49171953517) · baseline 354a716

## Confirmed changes

- Unit and category edits update bilingual names and normalized uniqueness keys in place. Codes remain stable. Deactivation is reversible and survives initialization.
- Inline catalog creation selects the new entry without reloading the parent form. Duplicate submissions show a dialog error while retaining the draft.
- Material and service forms display previously assigned inactive suppliers and units. Only existing assignments can be retained. New assignments require active entries. Materials apply the same rule to categories.
- SQLite checks catalog references on material writes and blocks removal of referenced codes. Foreign keys are enabled per application connection. Migrations validate relationships and seed missing service history. History writes share the business transaction.
- Password hashes, role enforcement, per-session CSRF checks on POST, session rotation, logout revocation, no-store responses and an external catalog script replace unrestricted access.
- Local backup creates a checked SQLite snapshot. Offline restore checks schema and integrity before atomic replacement. Snapshots omit live session tokens.
- CI checks two Python versions, upgrades a populated v0.4 fixture, runs browser flows and tags passing candidates. See README for setup and version policy.

## Evidence

| Check | Result |
| --- | --- |
| Backend | 13/13 local and on each CI Python version. Includes the seven original cases plus permissions, CSRF, login/logout, history rollback, relationship checks and recovery cases. |
| Upgrade | Loaded the exact baseline app in isolation. Created bilingual custom catalogs, a supplier, a material, a service and two prices for each. Disabled the supplier. All rows across seven tables matched after two initializations. SQLite integrity returned ok with no foreign key violations locally and in CI. |
| Playwright | 2/2 locally and in CI. Chromium exercised login, language links, computed RTL/LTR, navigation, both dialogs, duplicate names, cancellation, create/edit, enable/disable, supplier retention, both histories and logout in each language. |
| Recovery | Restored prices and cleared sessions. Rejected overwrites, empty, corrupt and orphaned snapshots without altering the live file. |

## Remaining limits

- No private user database was supplied. Rehearse on a copy before deployment. Unresolved legacy catalog codes stop migration for manual review. Direct restore requires a matching schema.
- Browser evidence covers the primary admin flows in desktop Chromium. Other engines, mobile layouts, visual alignment, assistive technology and exhaustive input combinations remain unverified. Role restrictions and login failures were checked with Flask clients.
- Draft retention covers inline additions with JavaScript. Other navigation, reload or a rejected main-form submission can discard edits.
- Keep local. No independent security audit, login throttling, MFA, encrypted storage, scheduled backups or multi-worker validation. Only one active login per account. Use private storage and a trusted operating system account.
- Manufacturing rules, automatic costing, cutting optimization and quotations remain future work. No merge or stable release has been approved.
