"""Rectangular carcass calculator. All persisted dimensions are tenths of a mm."""

import json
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
    return dict(
        schema=1,
        inputs=values,
        joint=data["joint"],
        panels=[sides, rails],
        tape=2 * (sides["length"] + rails["length"]) if e else 0,
    )


def install(app, connect, language):
    @app.route("/rules", methods=["GET", "POST"])
    def rules_page():
        lang = language()
        ar = lang == "ar"
        admin = g.user["role"] == "admin"
        writer = g.user["role"] != "viewer"
        form = request.form
        draft_id = request.values.get("draft", "")
        result = error = revision = None
        values = {}
        with connect() as c:
            if request.method == "POST":
                action = form.get("action")
                if not writer or (action == "publish" and not admin):
                    abort(403)
                c.execute("BEGIN IMMEDIATE")
                if action == "publish":
                    row = c.execute(
                        "SELECT * FROM rule_sets WHERE id=? AND generation=?",
                        (draft_id, form.get("generation")),
                    ).fetchone()
                    if not row:
                        abort(409)
                    payload = json.loads(row["draft"])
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
                    result = evaluate(form)
                    if action == "save":
                        names = [
                            form.get("name_" + l, "").strip() for l in ["ar", "en"]
                        ]
                        if any(not 1 <= len(n) <= 120 for n in names):
                            raise ValueError
                        args = (*names, json.dumps(result), g.user["username"])
                        if draft_id:
                            if not c.execute(
                                """UPDATE rule_sets SET name_ar=?,name_en=?,draft=?,author=?,
                                generation=generation+1,updated=CURRENT_TIMESTAMP WHERE id=? AND generation=?""",
                                (*args, draft_id, form.get("generation")),
                            ).rowcount:
                                abort(409)
                        else:
                            draft_id = c.execute(
                                "INSERT INTO rule_sets(name_ar,name_en,draft,author,generation) VALUES(?,?,?,?,1)",
                                args,
                            ).lastrowid
                        return redirect(
                            url_for("rules_page", lang=lang, draft=draft_id)
                        )
                except ValueError:
                    error = (
                        "راجع الأسماء والمقاسات والخلوص الداخلي"
                        if ar
                        else "Check names, dimensions and internal clearance"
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
                values = dict(row)
            if result and not form:
                values.update(
                    {k: v / 10 for k, v in result["inputs"].items()},
                    joint=result["joint"],
                )
            drafts = (
                c.execute(
                    "SELECT id,name_ar,name_en FROM rule_sets ORDER BY id DESC"
                ).fetchall()
                if writer
                else []
            )
            history = c.execute(
                "SELECT * FROM rule_revisions ORDER BY id DESC"
            ).fetchall()
        return render_template(
            "rules.html",
            lang=lang,
            ar=ar,
            writer=writer,
            admin=admin,
            fields=FIELDS,
            joints=JOINTS,
            values=values,
            result=result,
            error=error,
            draft_id=draft_id,
            drafts=drafts,
            revision=revision,
            history=[(r, json.loads(r["payload"])["name_" + lang]) for r in history],
        )
