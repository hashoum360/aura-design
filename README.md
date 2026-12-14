# Aura Design & Costing

Arabic and English furniture design and costing tools for local use. Aura Design uses its own SQLite database and has no AuraERP dependency. This version is v0.5.0-alpha.16 based on v0.4.1-rc.1. See [verification and limitations](CHANGELOG.md) and the [v0.5 technical plan](docs/rules.md).
Supplier management belongs to AuraERP. Aura Design works independently without synchronizing supplier data. Existing local supplier records and links are preserved for compatibility. They are hidden and have no effect on pricing or item availability.


## Workspace preview

[Sign in](docs/login.jpg) · [Arabic library](docs/library-ar1360.jpg) · [Mobile cards](docs/library-ar360.jpg) · [English design studio](docs/studio-en1360.jpg)

The library searches both item names and the displayed unit locally. Combine category and status filters or clear them to see all records. Add and edit items in a dialog. Use the studio shortcuts to jump between dimensions, components, pricing and saved designs. The interface bundles Vazirmatn variable fonts from @fontsource-variable/vazirmatn 5.3.1 under the [OFL](static/Vazirmatn-LICENSE.txt).

Screenshots use fictional records in Chromium. Desktop and 360px layouts were checked in Arabic and English. Physical phones and Safari remain unverified. Back up the SQLite file before upgrading. Startup adds catalog and service rate metadata and up to five measurement units.

## Start on Linux

Install Pango and DejaVu Sans for bilingual PDF generation. Poppler supplies pdftotext for the regression suite. On Ubuntu run `sudo apt-get install fonts-dejavu-core libpango-1.0-0 libpangoft2-1.0-0 poppler-utils` and install the updated Python requirements below.

Use Python 3.10 or 3.12. **Before importing the app or running any Flask command on an existing installation**, stop all writers and make a separate SQLite backup of the original. Startup automatically migrates the selected file. To rehearse the upgrade, set AURA_DB to the absolute path of a disposable copy.

```sh
umask 077
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app user owner admin
python app.py
```

Enter a unique password of at least 12 characters twice at the prompt. Open <http://127.0.0.1:5050/>. Keep this development build on loopback. The default file is aura_design.db beside app.py. Restrict filesystem access to the application owner. Neither the database nor snapshots are encrypted.

## Access and catalogs

Use the local user command with a username and role to create an account or replace its password and role. Replacing credentials revokes the previous session. There are no default credentials.

| Role | Allowed actions |
| --- | --- |
| viewer | Read catalogs, contacts and price histories |
| editor | Viewer access plus create, edit and toggle materials and manufacturing services, and add units and categories |
| admin | Editor access plus rename and toggle units and categories |

Account provisioning and database maintenance require operating system access. Login rotates the CSRF token and revokes prior logins for that account. Signed cookies are HttpOnly and SameSite Strict with a 30-minute sliding lifetime. A random key is generated per process unless AURA_SECRET_KEY is set to a private high-entropy value. Restart invalidates default sessions. AURA_HTTPS=1 sets Secure for HTTPS only. Plain HTTP is for loopback development.

Choose العربية or English for direction and labels. Use + beside a category or unit to add it without leaving a material draft. Admins can expand either catalog below the form to rename or disable entries. Board and Sheet are separate units. The Boards category requires three dimensions in mm. Changes to prices in EGP append integer piastres to history. Disabled entries stay available on records already using them.

## Recovery

For a **pre-upgrade** snapshot with the SQLite CLI, stop the app and run the following using a fresh private destination outside the repository.

```sh
sqlite3 -readonly aura_design.db ".backup '/private/path/before-upgrade.db'"
```

For the current schema, use new paths in an existing private directory. The backup command refuses overwrites. Stop all clients before restoration. Take a safety copy first.

```sh
python -m flask --app app backup /private/path/snapshot.db
# Later, with the server stopped
python -m flask --app app backup /private/path/before-restore.db
python -m flask --app app restore /private/path/snapshot.db
```

Restore replaces the database, including accounts and password hashes, after confirmation, matching schema and integrity checks. Sessions are cleared. Use only trusted snapshots. To recover a legacy snapshot or a database that cannot initialize, preserve the damaged file and sidecars separately, copy the known-good snapshot to a new path and start with AURA_DB pointing to that copy. Inspect both histories, counts and relationships before switching. Never commit local data or secrets.

## Reproduce checks

Run inside the virtual environment from a clone with the baseline commit available.

```sh
tmp=$(mktemp -d)
export AURA_DB="$tmp/tests.db"
python -m unittest discover -s tests -v
git show 354a7164b6fe07df8acf4cec1f129fc8950a2bea:app.py > "$tmp/legacy.py"
python migration_test.py "$tmp/legacy.py"
python -m pip install 'playwright>=1.50,<2'
python -m playwright install chromium
python browser_test.py -v
```

## Version policy

VERSION holds MAJOR.MINOR.PATCH with an optional -rc.N suffix. Increment patch for compatible fixes, minor for new capabilities and major for incompatible changes. Use annotated v-prefixed tags. Passing branch CI creates a candidate tag once per explicit candidate number. Never move an existing tag. After owner approval, remove the suffix, rerun checks and merge only with approval. Tag the approved passing main commit v0.4.1 separately. No automatic merge or stable release.

## Printable wardrobe documents

In Design studio, bind the material and service prices, choose margin or markup, then complete the Customer section. Preview and save. An admin publishes the saved draft. Open the published revision for the [document requirements](docs/rules.md#published-documents-in-alpha13). For a custom logo set AURA_LOGO_PNG to a readable local PNG file (up to 2048 pixels per side) before starting the server. Otherwise the Aura mark is used.

Illustrative Arabic PDFs with fictional data and sample rates — [quotation](docs/quote-ar.pdf), [production order](docs/order-ar.pdf), [internal cost report](docs/cost-ar.pdf).

### Product photo

In Design studio → Customer, choose one local .jpg or .jpeg file (up to 8 MiB and 25 megapixels). Check the preview, save the draft, then publish the saved version. The optional photo prints on its own page in the [customer quote example](docs/quote-ar.pdf) before the measured drawings. The example uses an illustrative JPEG of the Aura wardrobe artwork. Select a new file to replace it or check Remove photo and save. Previous publications retain their own copies.

## Reuse a saved design

Open Design studio → Saved designs and search by product, customer, date or D number. Writers can choose **Copy for new customer** on a draft or on a specific published revision. Enter a product name in either language and a new customer, review pricing and save as a new draft. Reopen the original directly only if you intend to update that draft.

Codes such as Wardrobe — Sam — 2026-12-14 — D0007 are internal. They do not replace the quotation number or appear on customer PDFs. The final number distinguishes designs even when product, customer and date match.

### Unpriced catalogs in alpha.16

Open **Awaiting prices** on the materials or manufacturing services page. Search either language, select a name and enter your actual rate. Boards also need dimensions. Fresh installations offer 37 materials and 25 services across cutting and preparation, assembly and installation, finishing and logistics. Existing matches keep their prices and history. Unpriced entries have no cost record and cannot be selected for estimates.

In Design Studio pricing, select the extra services required for this job. Enter quantities for manual services. Avoid charging transport through both a selected service and the delivery field. See [calculation rules](docs/rules.md).
