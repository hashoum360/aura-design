# Aura Design & Costing

Independent, local-first prototype for a bilingual (Arabic/English) furniture materials and hardware catalog, suppliers and manufacturing services. This repository is **not** AuraERP.

## Status (v0.4 prototype)

- Materials: names in Arabic/English, category, unit, price in integer piastres, board dimensions in mm, fixed grain and enabled/disabled state.
- Editable prices with history, including manufacturing service prices.
- Add custom categories and units of measure (including Board and Sheet).
- Suppliers and manufacturing services.
- SQLite schema initialization and additive migration for earlier prototypes.
- Language toggle with Arabic RTL / English LTR.

**Not implemented:** full wardrobe design, cut-list optimization, quotations, automatic costing, login/roles, production-ready security.

## Local installation

Requires Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5050. The app binds to localhost only. To access supplier management and manufacturing services open http://127.0.0.1:5050/operations.

## Data migration

Stop the app and **back up `aura_design.db`** before replacing code. Database is stored in the same folder as `app.py`. Never commit the database or private supplier details to GitHub.

## Verification notes

2026-12-14: Python syntax validated. SQLite initialization, repeated migrations, basic price-history preservation, `PRAGMA integrity_check`, and `PRAGMA foreign_key_check` were checked in isolation. Flask couldn't be installed in the build environment due to network/DNS restrictions. Web UI, routes, browser interactions and runtime migrations of real existing databases remain unverified. Treat this as a development prototype only.

## Security warning

No user authentication and no CSRF protection; run **only on a trusted machine bound to localhost**. Do not expose this version via a reverse proxy, public IP, or Tailscale. Do not upload the production database to this public repository.

## Future

Manufacturing rules, parametric wardrobes, automated bills of materials, cutting/nesting, cost and profit estimates, 2D/3D previews, quotation PDFs, and test automation.
