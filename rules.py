"""Rectangular carcass calculator. All persisted dimensions are tenths of a mm."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo
import costing
import documents
import photos
import interior
import fronts
import re
from flask import abort, g, redirect, render_template, request, url_for

FIELDS = {
    "width": ("العرض الخارجي", "Outer width"),
    "height": ("الارتفاع الخارجي", "Outer height"),
    "depth": ("عمق الهيكل", "Carcass depth"),
    "side": ("سُمك الجانب", "Side thickness"),
    "rail": ("سُمك السقف والقاعدة", "Top and bottom thickness"),
    "edge": ("سُمك شريط الحافة الأمامية", "Front edge thickness"),
    "trim": ("سماحية القطع لكل طرف", "Trim per end"),
}
JOINTS = {
    "between": ("السقف والقاعدة بين الجانبين", "Top and bottom between sides"),
    "full": ("السقف والقاعدة بعرض كامل", "Full-width top and bottom"),
}


def migrate(c):
    c.execute("""CREATE TABLE IF NOT EXISTS rule_sets(
        id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT NOT NULL,
        draft TEXT NOT NULL, generation INTEGER NOT NULL, author TEXT NOT NULL,
        updated TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS rule_revisions(
        id INTEGER PRIMARY KEY, set_id INTEGER NOT NULL REFERENCES rule_sets(id),
        revision INTEGER NOT NULL, payload TEXT NOT NULL, author TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(set_id,revision))""")
    for action in ("UPDATE", "DELETE"):
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS freeze_revision_{action}
            BEFORE {action} ON rule_revisions BEGIN
            SELECT RAISE(ABORT,'immutable revision'); END""")


def tenths(value):
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9])?", value):
        raise ValueError
    integer, _, fraction = value.partition(".")
    return int(integer) * 10 + int(fraction or 0)


def apply_tape(result, data):
    """Measure the four trimmed substrate edges once per cut piece."""
    trim = result["inputs"]["trim"]
    enabled = bool(
        result["inputs"]["edge"] or data.get("cost_tape") or data.get("cost_edging")
    )
    for panel in result["panels"]:
        length = panel["blank_length"] - 2 * trim
        width = panel["blank_depth"] - 2 * trim
        panel["perimeter"] = 2 * (length + width)
    result["tape_basis"] = "trimmed_perimeter"
    result["tape"] = (
        sum(p["perimeter"] * p["qty"] for p in result["panels"]) if enabled else 0
    )
    return result


def evaluate(data):
    values = {k: tenths(data.get(k, "")) for k in FIELDS}
    w, h, d, s, t, e, a = values.values()
    if (
        data.get("joint") not in JOINTS
        or not s
        or not t
        or w <= 2 * s
        or h <= 2 * t
        or d <= e
        or max(w, h, d) > 1000000
        or max(s, t, e, a) > 10000
    ):
        raise ValueError
    between = data["joint"] == "between"

    def panel(length, thickness, formula):
        return dict(
            length=length,
            depth=d,
            thickness=thickness,
            blank_length=length + 2 * a,
            blank_depth=d - e + 2 * a,
            formula=formula,
        )

    sides = panel(h if between else h - 2 * t, s, "H" if between else "H − 2T")
    rails = panel(w - 2 * s if between else w, t, "W − 2S" if between else "W")
    sides.update(part="side", qty=2)
    rails.update(part="rail", qty=2)
    return apply_tape(
        dict(
            schema=1,
            inputs=values,
            joint=data["joint"],
            panels=[sides, rails],
        ),
        data,
    )


OPTIONS = {
    **interior.FIELDS,
    "back_thickness": ("سمك الظهر الخارجي", "Applied back thickness"),
    "back_inset": ("تراجع الظهر من كل طرف", "Back margin per edge"),
    "doors": ("عدد الأبواب الخارجية", "Overlay door count"),
    "door_thickness": ("سمك الباب", "Door thickness"),
    "gap": ("الخلوص المحيطي وبين الأبواب", "Perimeter and inter-door gap"),
    "threshold": ("حد ارتفاع الباب للمفصلات", "Hinge height threshold"),
    "low": ("مفصلات لكل باب حتى الحد", "Hinges per door up to threshold"),
    "high": ("مفصلات لكل باب فوق الحد", "Hinges per door above threshold"),
    "corners": (
        "زوايا لكل ركن من الأركان الأربعة",
        "Brackets per corner, four corners",
    ),
    "lights": ("عدد مسارات الإضاءة الأفقية", "Horizontal lighting runs"),
    "offset": ("تراجع الإضاءة من كل طرف", "Lighting setback at each end"),
}
COUNTS = {"bays", "shelves", "drawers", "doors", "low", "high", "corners", "lights"}
PARTS = {
    "side": ("الجوانب", "Sides"),
    "rail": ("السقف والقاعدة", "Top and bottom"),
    "back": ("الظهر", "Back"),
    "door": ("الأبواب", "Doors"),
    **interior.PARTS,
}


def catalog(c):
    return {
        str(row["id"]): dict(row)
        for row in c.execute(
            """
        SELECT m.id,m.name_ar,m.name_en,m.unit,m.category,m.thickness_mm,
               m.length_mm,m.width_mm,m.grain,m.price_minor
        FROM materials m JOIN units_of_measure u ON m.unit=u.code
        JOIN categories k ON k.code=m.category
        WHERE m.active AND u.active AND k.active AND m.category='board'
        AND m.length_mm>0 AND m.width_mm>0 AND m.thickness_mm>0 AND m.unit IN ('sheet','sheet_new') ORDER BY m.id"""
        )
    }


def snapshot_valid(result, boards):
    return all(
        boards.get(str(item["id"])) == item
        for item in result.get("materials", {}).values()
    )


def extend(data, result, boards):
    v = result["inputs"]
    w, h, s, d, a = (v[k] for k in ("width", "height", "side", "depth", "trim"))
    opts = {k: data[k] for k in OPTIONS if data.get(k)}

    def number(key):
        raw = opts.get(key, "")
        if key in COUNTS:
            if not re.fullmatch("[0-9]{1,3}", raw) or int(raw) == 0:
                raise ValueError
            return int(raw)
        return tenths(raw)

    panels = dict(zip(("side", "rail"), result["panels"]))

    def extra(key, length, width, thickness, qty, formula):
        if min(length, width, thickness) <= 0 or thickness > 10000:
            raise ValueError
        panels[key] = dict(
            part=key,
            length=length,
            depth=width,
            thickness=thickness,
            qty=qty,
            blank_length=length + 2 * a,
            blank_depth=width + 2 * a,
            formula=formula,
        )

    totals = {}
    if opts.keys() & {"back_thickness", "back_inset"}:
        inset = number("back_inset")
        extra(
            "back",
            h - 2 * inset,
            w - 2 * inset,
            number("back_thickness"),
            1,
            "(H − 2B) × (W − 2B)",
        )
    mode = data.get("front_mode", "equal")
    if mode != "equal":
        opts.pop("doors", None)
    if mode == "sliding":
        for k in ("threshold", "low", "high"):
            opts.pop(k, None)
    if mode == "equal" and opts.keys() & {
        "doors",
        "door_thickness",
        "gap",
        "threshold",
        "low",
        "high",
    }:
        count = number("doors")
        gap = number("gap")
        height = h - 2 * gap
        width, remainder = divmod(w - (count + 1) * gap, count)
        if remainder:
            raise ValueError
        extra(
            "door",
            height,
            width,
            number("door_thickness"),
            count,
            "(H − 2G) × ((W − (N+1)G) / N)",
        )
        if opts.keys() & {"threshold", "low", "high"}:
            limit, low, high = map(number, ("threshold", "low", "high"))
            if not limit or high < low:
                raise ValueError
            totals["hinges"] = count * (low if height <= limit else high)
    if "corners" in opts:
        totals["brackets"] = 4 * number("corners")
    if opts.keys() & {"lights", "offset"}:
        run = w - 2 * s - 2 * number("offset")
        if run <= 0:
            raise ValueError
        totals["lighting"] = run * number("lights")
    try:
        interior.build(result, opts, number, extra, panels, totals, data, tenths)
    except ValueError as exc:
        raise interior.InvalidInterior from exc
    try:
        fronts.build(result, data, opts, number, tenths, panels, extra, totals)
    except ValueError as exc:
        raise fronts.InvalidFront from exc
    materials = {}
    for key in PARTS:
        code = data.get(key + "_id")
        if not code:
            continue
        board = boards.get(code)
        matches = [panel for panel in panels.values() if panel["part"] == key]
        if not board or not matches:
            raise ValueError
        for panel in matches:
            length, width = panel["blank_length"], panel["blank_depth"]
            L, W = board["length_mm"] * 10, board["width_mm"] * 10
            if board["thickness_mm"] * 10 != panel["thickness"] or not (
                (length <= L and width <= W)
                or (not board["grain"] and length <= W and width <= L)
            ):
                raise ValueError
        materials[key] = board
    result.update(
        schema=2,
        options=opts,
        materials=materials,
        totals=totals,
        panels=list(panels.values()),
    )
    return apply_tape(result, data)


class InvalidProductName(ValueError):
    pass


def save_design(c, result, form, draft_id, lang, author):
    names = [form.get("name_" + key, "").strip() for key in ("ar", "en")]
    if not any(names) or any(len(name) > 120 for name in names):
        raise InvalidProductName
    ar, en = names
    ar, en = ar or en, en or ar
    if draft_id:
        row = c.execute(
            "SELECT id,updated,json_extract(draft,'$.code_date') AS day,json_extract(draft,'$.code_lang') AS language FROM rule_sets WHERE id=? AND generation=?",
            (draft_id, form.get("generation")),
        ).fetchone()
        if not row:
            abort(409)
        day = row["day"] or row["updated"][:10]
        lang = row["language"] or lang
        ident = row["id"]
    else:
        day = datetime.now(ZoneInfo("Africa/Cairo")).date().isoformat()
        ident = c.execute(
            "INSERT INTO rule_sets(name_ar,name_en,draft,author,generation) VALUES(?,?,'{}',?,0)",
            (ar, en, author),
        ).lastrowid
    customer = result["public"]["quote_customer"] or (
        "بدون عميل" if lang == "ar" else "Unassigned"
    )
    product = ar if lang == "ar" else en
    result.update(
        code_date=day,
        code_lang=lang,
        design_code=f"{product} — {customer} — {day} — D{ident:04d}",
    )
    c.execute(
        """UPDATE rule_sets SET name_ar=?,name_en=?,draft=?,author=?,
                 generation=generation+1,updated=CURRENT_TIMESTAMP WHERE id=?""",
        (ar, en, json.dumps(result), author, ident),
    )
    return ident


def copy_values(values):
    # Reuse geometry and catalog bindings, never the previous customer's terms.
    for field in (
        "draft",
        "generation",
        "name_ar",
        "name_en",
        "quote_customer",
        "quote_phone",
        "quote_spec",
        "quote_payment",
        "quote_delivery",
        "transport",
        "expenses",
        "rate",
        "method",
        "vat",
    ):
        values.pop(field, None)


def install(app, connect, language):
    documents.install(app, connect, language, PARTS)

    @app.route("/rules", methods=["GET", "POST"])
    def rules_page():
        lang = language()
        ar = lang == "ar"
        admin = g.user["role"] == "admin"
        writer = g.user["role"] != "viewer"
        form = request.form
        draft_id = request.values.get("draft", "")
        copying = request.args.get("copy") == "1" or form.get("copying") == "1"
        if copying:
            if not writer:
                abort(403)
            if request.method == "POST" and (
                draft_id or form.get("action") == "publish"
            ):
                abort(400)
            if request.method == "GET" and not (
                draft_id or request.args.get("revision")
            ):
                abort(400)
        result = error = revision = None
        photo = ""
        removed = bool(form.get("remove_photo"))
        values = {}
        with connect() as c:
            c.execute("BEGIN IMMEDIATE" if request.method == "POST" else "BEGIN")
            boards = catalog(c)
            available = costing.choices(c)
            if request.method == "POST":
                action = form.get("action")
                if not writer or (action == "publish" and not admin):
                    abort(403)

                if action == "publish":
                    row = c.execute(
                        "SELECT * FROM rule_sets WHERE id=? AND generation=?",
                        (draft_id, form.get("generation")),
                    ).fetchone()
                    if not row:
                        abort(409)
                    payload = json.loads(row["draft"])
                    if not snapshot_valid(payload, boards) or not costing.valid(
                        payload, available
                    ):
                        abort(
                            409,
                            "تغيرت الخامة أو الخدمة. راجع المسودة واحفظها / Material or service changed. Review and save the draft again.",
                        )
                    if payload.get("front", {}).get("conflicts"):
                        abort(409, "تعارض حركة الدرج / Drawer access conflict")
                    if not payload.get("logo"):
                        try:
                            payload["logo"] = documents.logo()
                        except (OSError, ValueError):
                            abort(409, "راجع ملف الشعار / Check AURA_LOGO_PNG")
                    payload.update(name_ar=row["name_ar"], name_en=row["name_en"])
                    number = c.execute(
                        "SELECT coalesce(max(revision),0)+1 FROM rule_revisions WHERE set_id=?",
                        (draft_id,),
                    ).fetchone()[0]
                    rid = c.execute(
                        "INSERT INTO rule_revisions(set_id,revision,payload,author) VALUES(?,?,?,?)",
                        (draft_id, number, json.dumps(payload), g.user["username"]),
                    ).lastrowid
                    c.execute(
                        "UPDATE rule_sets SET generation=generation+1 WHERE id=?",
                        (draft_id,),
                    )
                    return redirect(url_for("rules_page", lang=lang, revision=rid))
                if action not in ("preview", "save"):
                    abort(400)
                values = form
                try:
                    photo = photos.previous(c, draft_id)
                    upload = request.files.get("quote_photo")
                    if upload:
                        photo = photos.normalize(upload)
                        removed = False
                    elif removed:
                        photo = ""
                    result = extend(form, evaluate(form), boards)
                    kerf = tenths(form.get("kerf") or "0")
                    result["cost"] = costing.estimate(result, form, available, kerf)
                    result["pricing"] = costing.pricing(result["cost"], form)
                    if result.get("front", {}).get("conflicts"):
                        result["pricing"].pop("sale", None)
                        result["pricing"].pop("profit", None)
                    result["schema"] = 9
                    result["public"] = documents.public_details(form)
                    if photo:
                        result["photo"] = photo
                    if action == "save":
                        draft_id = save_design(
                            c, result, form, draft_id, lang, g.user["username"]
                        )
                        return redirect(
                            url_for("rules_page", lang=lang, draft=draft_id)
                        )
                except InvalidProductName:
                    result = None
                    error = (
                        "أدخل اسم المنتج بالعربية أو الإنجليزية حتى 120 حرفًا."
                        if ar
                        else "Enter a product name in Arabic or English, up to 120 characters."
                    )
                except photos.InvalidPhoto:
                    error = (
                        "اختر صورة JPEG سليمة حتى 8 ميجابايت و25 مليون بكسل."
                        if ar
                        else "Select a valid JPEG up to 8 MiB and 25 megapixels."
                    )
                except fronts.InvalidFront:
                    result = None
                    error = (
                        "راجع نوع الأبواب والسُمك والخلوص ومقاسات العتاد. يجب أن يقبل عرض الضلفة دقة 0.1 مم."
                        if ar
                        else "Check door mode, thickness, gaps and hardware inputs. Leaf width must divide exactly to 0.1 mm."
                    )
                except interior.InvalidInterior:
                    result = None
                    error = (
                        "تحقق من مجموع عروض الأقسام وارتفاعات الفتحات وخلوص الأدراج ومساحة الأرفف ومقاسات ماسورة التعليق داخل الفتحة العلوية."
                        if ar
                        else "Check bay widths and opening heights, drawer clearance, shelf space and rail fit in the top opening."
                    )
                except costing.InvalidPrice:
                    result = None
                    error = (
                        "أدخل مبالغ موجبة أو صفرًا وحدد طريقة الربح والنسبة. هامش البيع أقل من 100٪."
                        if ar
                        else "Use nonnegative amounts and select both method and rate. Margin must be below 100%."
                    )
                except costing.InvalidBinding:
                    result = None
                    error = (
                        "راجع توافر البند والكمية. أدخل الكميات اليدوية وحدد الألواح قبل حساب عددها وأكمل تسعير الخامات قبل احتساب النسبة."
                        if ar
                        else "Check availability and positive quantities. Enter manual quantities, link sheets before counting them and price materials before applying percentages."
                    )
                except ValueError:
                    result = None
                    error = (
                        "راجع مجموعات الحقول والمقاسات وتوافق الألواح. يجب أن يكون عرض الباب دقيقًا لأقرب عُشر مم"
                        if ar
                        else "Check field groups, dimensions and board fit. Door widths must divide exactly to 0.1 mm."
                    )
            elif request.args.get("revision"):
                revision = c.execute(
                    "SELECT * FROM rule_revisions WHERE id=?",
                    (request.args["revision"],),
                ).fetchone()
                if not revision:
                    abort(404)
                result = json.loads(revision["payload"])
                draft_id = ""
            elif draft_id:
                if not writer:
                    abort(403)
                row = c.execute(
                    "SELECT * FROM rule_sets WHERE id=?", (draft_id,)
                ).fetchone()
                if not row:
                    abort(404)
                result = json.loads(row["draft"])
                values = {k: row[k] for k in ("name_ar", "name_en", "generation")}
            if result and not form:
                photo = result.get("photo", "")
                values.update(result.get("options", {}))
                values.update(result.get("public", {}))
                if result.get("front"):
                    values.update(result["front"]["settings"])
                    values.pop("doors", None)
                values.update(result.get("interior", {}).get("settings", {}))
                values.update(result.get("pricing", {}).get("inputs", {}))
                if "cost" in result:
                    cost = result["cost"]
                    for code, extra in cost.get("extras", {}).items():
                        values["extra_" + code] = "1"
                        values["qty_" + code] = extra["manual"]
                    values["kerf"] = cost["kerf"] / 10
                    values.update(
                        {"cost_" + k: str(v["id"]) for k, v in cost["selected"].items()}
                    )
                values.update(
                    {
                        k + "_id": str(m["id"])
                        for k, m in result.get("materials", {}).items()
                    }
                )
                values.update(
                    {k: v / 10 for k, v in result["inputs"].items()},
                    joint=result["joint"],
                )
                if copying:
                    copy_values(values)
                    result = revision = None
                    draft_id = photo = ""
            drafts = (
                c.execute(
                    "SELECT id,name_ar,name_en,updated,json_extract(draft,'$.design_code') AS code,json_extract(draft,'$.public.quote_customer') AS customer FROM rule_sets ORDER BY id DESC"
                ).fetchall()
                if writer
                else []
            )
            history = c.execute(
                "SELECT id,set_id,revision,created,json_extract(payload,'$.design_code') AS code,json_extract(payload,'$.public.quote_customer') AS customer,json_extract(payload,'$.name_ar') AS name_ar,json_extract(payload,'$.name_en') AS name_en FROM rule_revisions ORDER BY id DESC",
            ).fetchall()
        return render_template(
            "rules.html",
            lang=lang,
            ar=ar,
            writer=writer,
            admin=admin,
            fields=FIELDS,
            options=OPTIONS,
            counts=COUNTS,
            parts=PARTS,
            boards=boards,
            available=available,
            bindings=costing.BINDINGS,
            details=documents.DETAILS,
            units=costing.UNITS,
            money=costing.money,
            stale=bool(
                result
                and not revision
                and (
                    not snapshot_valid(result, boards)
                    or not costing.valid(result, available)
                )
            ),
            joints=JOINTS,
            values=values,
            result=result,
            error=error,
            draft_id=draft_id,
            drafts=drafts,
            revision=revision,
            history=history,
            copying=copying,
            photo=photo,
            photo_signature=photos.signature(photo) if photo and request.form else "",
            removed=removed,
        )
