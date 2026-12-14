import catalog
import rules
import os, security, storage
import sqlite3, uuid, unicodedata
from pathlib import Path
from decimal import Decimal, InvalidOperation
from flask import (
    Flask,
    request,
    redirect,
    render_template,
    abort,
    make_response,
    url_for,
)

app = Flask(__name__)
DB = Path(os.environ.get("AURA_DB", Path(__file__).with_name("aura_design.db")))
app.jinja_env.globals["version"] = (
    Path(__file__).with_name("VERSION").read_text().strip()
)


def key(s):
    return unicodedata.normalize("NFKC", s).strip().casefold()


def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init():
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT NOT NULL, unit TEXT NOT NULL, price_minor INTEGER NOT NULL CHECK(price_minor>=0))"
        )
        for table in ("units_of_measure", "categories"):
            c.execute(
                f"CREATE TABLE IF NOT EXISTS {table}(code TEXT PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,ar_key TEXT UNIQUE NOT NULL,en_key TEXT UNIQUE NOT NULL,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))"
            )
        for table, items in [
            (
                "units_of_measure",
                [
                    ("sheet", "لوح", "Board"),
                    ("sheet_new", "شيت", "Sheet"),
                    ("piece", "قطعة", "Piece"),
                    ("set", "طقم", "Set"),
                    ("m", "متر طولي", "Linear metre"),
                    ("m2", "متر مربع", "Square metre"),
                    ("hour", "ساعة", "Hour"),
                    ("kg", "كيلوجرام", "Kilogram"),
                    ("profile", "عود", "Profile"),
                ],
            ),
            (
                "categories",
                [
                    ("other", "غير مصنف", "Unclassified"),
                    ("board", "ألواح", "Boards"),
                    ("hardware", "إكسسوارات", "Hardware"),
                    ("edge", "شريط حواف", "Edging"),
                    ("service", "خدمات", "Services"),
                ],
            ),
        ]:
            for code, a, e in items:
                c.execute(
                    f"INSERT OR IGNORE INTO {table}(code,name_ar,name_en,ar_key,en_key) VALUES(?,?,?,?,?)",
                    (code, a, e, key(a), key(e)),
                )
        cols = {r[1] for r in c.execute("PRAGMA table_info(materials)")}
        for name, typ in [
            ("category", "TEXT NOT NULL DEFAULT 'other'"),
            ("length_mm", "INTEGER"),
            ("width_mm", "INTEGER"),
            ("thickness_mm", "INTEGER"),
            ("grain", "INTEGER NOT NULL DEFAULT 0"),
            ("active", "INTEGER NOT NULL DEFAULT 1"),
        ]:
            if name not in cols:
                c.execute(f"ALTER TABLE materials ADD COLUMN {name} {typ}")
        c.execute(
            "CREATE TABLE IF NOT EXISTS price_history(id INTEGER PRIMARY KEY,material_id INTEGER NOT NULL REFERENCES materials(id),price_minor INTEGER NOT NULL,recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        c.execute(
            "INSERT INTO price_history(material_id,price_minor) SELECT id,price_minor FROM materials m WHERE NOT EXISTS(SELECT 1 FROM price_history h WHERE h.material_id=m.id)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS manufacturing_services(id INTEGER PRIMARY KEY,name_ar TEXT NOT NULL,name_en TEXT NOT NULL,unit TEXT NOT NULL REFERENCES units_of_measure(code),price_minor INTEGER NOT NULL CHECK(price_minor>=0),supplier_id INTEGER REFERENCES suppliers(id),active INTEGER NOT NULL DEFAULT 1)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS service_price_history(id INTEGER PRIMARY KEY,service_id INTEGER NOT NULL REFERENCES manufacturing_services(id),price_minor INTEGER NOT NULL,recorded_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        if "supplier_id" not in cols:
            c.execute(
                "ALTER TABLE materials ADD COLUMN supplier_id INTEGER REFERENCES suppliers(id)"
            )

        storage.migrate(c)
        rules.migrate(c)
        catalog.migrate(c, key)


def language():
    return (
        "en"
        if request.values.get("lang", request.cookies.get("lang")) == "en"
        else "ar"
    )


def names():
    a = request.form.get("name_ar", "").strip()
    e = request.form.get("name_en", "").strip()
    if not a or not e or max(len(a), len(e)) > 200:
        raise ValueError()
    return a, e


def money(s):
    p = Decimal(s)
    if not p.is_finite() or p < 0 or p > 100000000 or p.as_tuple().exponent < -2:
        raise ValueError()
    m = p * 100
    if not p.is_finite() or p < 0 or p > 100000000 or m != m.to_integral_value():
        raise ValueError()
    return int(m)


def dimension(s):
    if not s:
        return None
    n = int(s)
    if not 0 < n <= 100000:
        raise ValueError()
    return n


@app.route("/", methods=["GET", "POST"])
def index():
    lang = language()
    ar = lang == "ar"
    error = None
    with connect() as c:
        if request.method == "POST":
            try:
                a, e = names()
                u = request.form["unit"]
                cat = request.form["category"]
                p = money(request.form["price"])
                dims = [
                    dimension(request.form.get(k, ""))
                    for k in ("length_mm", "width_mm", "thickness_mm")
                ]
                grain = int("grain" in request.form)
                mid = request.form.get("id", "")
                c.execute("BEGIN IMMEDIATE")
                old = c.execute("SELECT * FROM materials WHERE id=?", (mid,)).fetchone()
                for table, code in [("units_of_measure", u), ("categories", cat)]:
                    if (
                        code
                        != (
                            old["unit" if table == "units_of_measure" else "category"]
                            if old
                            else None
                        )
                        and not c.execute(
                            f"SELECT 1 FROM {table} WHERE code=? AND active=1", (code,)
                        ).fetchone()
                    ):
                        raise ValueError()
                if request.form.get("supplier_id"):
                    raise ValueError()
                if cat == "board" and not all(dims):
                    raise ValueError()
                if mid:
                    old = c.execute(
                        "SELECT * FROM materials WHERE id=?", (mid,)
                    ).fetchone()
                    if not old:
                        raise ValueError()
                    c.execute(
                        "UPDATE materials SET name_ar=?,name_en=?,unit=?,price_minor=?,category=?,length_mm=?,width_mm=?,thickness_mm=?,grain=? WHERE id=?",
                        (a, e, u, p, cat, *dims, grain, mid),
                    )
                    if old["price_minor"] != p:
                        c.execute(
                            "INSERT INTO price_history(material_id,price_minor) VALUES(?,?)",
                            (mid, p),
                        )
                else:
                    mid = c.execute(
                        "INSERT INTO materials(name_ar,name_en,unit,price_minor,category,length_mm,width_mm,thickness_mm,grain) VALUES(?,?,?,?,?,?,?,?,?)",
                        (a, e, u, p, cat, *dims, grain),
                    ).lastrowid
                    c.execute(
                        "INSERT INTO price_history(material_id,price_minor) VALUES(?,?)",
                        (mid, p),
                    )
                catalog.link(c, "material", request.form.get("starter"), mid, a, e)
                return redirect(url_for("index", lang=lang))
            except (ValueError, InvalidOperation, KeyError, sqlite3.IntegrityError):
                c.rollback()
                error = (
                    "راجع البيانات والمقاسات والسعر"
                    if ar
                    else "Check names, dimensions and price."
                )
        units = c.execute("SELECT * FROM units_of_measure ORDER BY rowid").fetchall()
        cats = c.execute("SELECT * FROM categories ORDER BY rowid").fetchall()
        pending, starter = catalog.preview(c, "material", request.args.get("starter"))
        rows = c.execute("SELECT * FROM materials ORDER BY id DESC").fetchall()
        edit = c.execute(
            "SELECT * FROM materials WHERE id=?", (request.args.get("edit"),)
        ).fetchone()
        history = c.execute(
            "SELECT * FROM price_history WHERE material_id=? ORDER BY id DESC",
            (request.args.get("history"),),
        ).fetchall()
    r = make_response(
        render_template(
            "page.html",
            ar=ar,
            lang=lang,
            units=units,
            cats=cats,
            rows=rows,
            edit=edit or starter,
            starter=starter,
            pending=pending,
            groups=catalog.GROUPS,
            history=history,
            error=error or request.args.get("error"),
            selected=request.args.get("unit"),
            selected_cat=request.args.get("category"),
            ul={r["code"]: r["name_ar" if ar else "name_en"] for r in units},
            cl={r["code"]: r["name_ar" if ar else "name_en"] for r in cats},
        )
    )
    r.set_cookie("lang", lang, samesite="Lax")
    return r


@app.post("/lookup/<kind>")
def lookup(kind):
    table = {"unit": "units_of_measure", "category": "categories"}.get(kind)
    if not table:
        abort(404)
    lang = language()
    code = request.form.get("code")
    inline = request.headers.get("Accept") == "application/json"
    try:
        with connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if code:
                if request.form.get("toggle"):
                    result = c.execute(
                        f"UPDATE {table} SET active=1-active WHERE code=?", (code,)
                    )
                else:
                    a, e = names()
                    result = c.execute(
                        f"UPDATE {table} SET name_ar=?,name_en=?,ar_key=?,en_key=? WHERE code=?",
                        (a, e, key(a), key(e), code),
                    )
                if not result.rowcount:
                    abort(404)
                return redirect(url_for("index", lang=lang))
            a, e = names()
            code = uuid.uuid4().hex
            c.execute(
                f"INSERT INTO {table}(code,name_ar,name_en,ar_key,en_key) VALUES(?,?,?,?,?)",
                (code, a, e, key(a), key(e)),
            )
    except (ValueError, sqlite3.IntegrityError):
        error = "اسم مكرر أو غير صالح" if lang == "ar" else "Duplicate or invalid name"
        if inline:
            return {"error": error}, 422
        return redirect(url_for("index", lang=lang, error=error))
    if inline:
        return {"code": code, "label": a if lang == "ar" else e}
    return redirect(url_for("index", lang=lang, **{kind: code}))


@app.post("/toggle/<int:mid>")
def toggle(mid):
    with connect() as c:
        c.execute("UPDATE materials SET active=1-active WHERE id=?", (mid,))
    return redirect(url_for("index", lang=language()))


@app.route("/operations", methods=["GET", "POST"])
def operations():
    lang = language()
    ar = lang == "ar"
    error = None
    with connect() as c:
        if request.method == "POST":
            try:
                kind = request.form["kind"]
                if kind != "service" or request.form.get("supplier_id"):
                    raise ValueError()
                table = "manufacturing_services"
                mid = request.form.get("id") or None
                c.execute("BEGIN IMMEDIATE")
                old = c.execute(f"SELECT * FROM {table} WHERE id=?", (mid,)).fetchone()
                if request.form.get("toggle"):
                    if not old:
                        raise ValueError()
                    c.execute(f"UPDATE {table} SET active=1-active WHERE id=?", (mid,))
                else:
                    a, e = names()
                    u = request.form["unit"]
                    p = money(request.form["price"])
                    if (
                        not (old and old["unit"] == u)
                        and not c.execute(
                            "SELECT 1 FROM units_of_measure WHERE code=? AND active=1",
                            (u,),
                        ).fetchone()
                    ):
                        raise ValueError()
                    basis = request.form.get("basis")
                    previous = c.execute(
                        "SELECT basis FROM service_rules WHERE service_id=?", (mid,)
                    ).fetchone()
                    old_basis = previous[0] if previous else "legacy"
                    if basis is None:
                        basis = old_basis
                    if (
                        basis == "legacy"
                        and u not in ("piece", "set", "m")
                        and not (old and old["unit"] == u and old_basis == "legacy")
                    ):
                        basis = "manual"
                    allowed = catalog.allowed(c)
                    if (
                        basis not in catalog.BASES
                        or (basis in allowed and u not in allowed[basis])
                        or (basis == "percent" and p > 10000)
                    ):
                        raise ValueError
                    vals = (a, e, u, p)
                    fields = "name_ar,name_en,unit,price_minor"
                    if mid and not old:
                        raise ValueError()
                    if mid:
                        c.execute(
                            f"UPDATE {table} SET "
                            + ",".join(f + "=?" for f in fields.split(","))
                            + " WHERE id=?",
                            (*vals, mid),
                        )
                    else:
                        mid = c.execute(
                            f"INSERT INTO {table}({fields}) VALUES("
                            + ",".join("?" for _ in vals)
                            + ")",
                            vals,
                        ).lastrowid
                    catalog.link(c, "service", request.form.get("starter"), mid, a, e)
                    c.execute(
                        "INSERT INTO service_rules(service_id,basis) VALUES(?,?) ON CONFLICT(service_id) DO UPDATE SET basis=excluded.basis",
                        (mid, basis),
                    )
                    if (
                        not old
                        or old["price_minor"] != p
                        or old_basis != basis
                        or old["unit"] != u
                    ):
                        history_id = c.execute(
                            "INSERT INTO service_price_history(service_id,price_minor) VALUES(?,?)",
                            (mid, p),
                        ).lastrowid
                        c.execute(
                            "INSERT INTO service_rate_basis(history_id,basis,unit) VALUES(?,?,?)",
                            (history_id, basis, u),
                        )
                return redirect(url_for("operations", lang=lang))
            except (ValueError, KeyError, InvalidOperation, sqlite3.IntegrityError):
                c.rollback()
                error = "راجع البيانات" if ar else "Check input values"
        pending, starter = catalog.preview(c, "service", request.args.get("starter"))
        allowed = catalog.allowed(c)
        services = c.execute(
            "SELECT s.*,coalesce(r.basis,'legacy') AS basis,(SELECT category FROM starter_items WHERE service_id=s.id LIMIT 1) AS group_name FROM manufacturing_services s LEFT JOIN service_rules r ON s.id=r.service_id"
        ).fetchall()
        units = c.execute("SELECT * FROM units_of_measure").fetchall()
        kind = request.args.get("kind")
        edit = next(
            (
                r
                for r in services
                if str(r["id"]) == request.args.get("edit") and kind == "service"
            ),
            None,
        )
        history = c.execute(
            "SELECT h.*,b.basis,b.unit FROM service_price_history h LEFT JOIN service_rate_basis b ON b.history_id=h.id WHERE h.service_id=? ORDER BY h.id DESC",
            (request.args.get("history"),),
        ).fetchall()
    return render_template(
        "ops.html",
        ar=ar,
        lang=lang,
        services=services,
        units=units,
        kind=kind,
        edit=edit or starter,
        starter=starter,
        pending=pending,
        groups=catalog.GROUPS,
        bases=catalog.BASES,
        allowed=allowed,
        error=error,
        history=history,
        ul={u["code"]: u["name_ar" if ar else "name_en"] for u in units},
    )


rules.install(app, connect, language)
security.install(app, connect, language)
storage.install(app, lambda: DB)
init()
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050)
