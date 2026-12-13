"""Exports use published snapshots only."""

import csv
import json
from io import StringIO

from flask import Response, abort, render_template
from weasyprint import HTML

from costing import money


def quote_html(row, data, lang):
    # Pass only customer-facing fields. Even draft titles may contain private notes.
    if "sale" not in data.get("pricing", {}) or data["cost"]["missing"]:
        abort(409, "السعر غير مكتمل / Incomplete price")
    dims = data["inputs"]
    return render_template(
        "quote.html",
        lang=lang,
        ar=lang == "ar",
        number=row["id"],
        issued=row["created"][:10],
        size=" × ".join(str(dims[k] / 10) for k in ("width", "height", "depth")),
        door_type=data.get("front", {}).get("mode", "equal"),
        doors=int(data.get("options", {}).get("doors", 0)),
        back="back_thickness" in data.get("options", {}),
        interior=data.get("interior"),
        price=money(data["pricing"]["sale"]),
    )


def cut_csv(data, parts, lang):
    buf = StringIO()
    out = csv.writer(buf)
    ar = lang == "ar"
    out.writerow(
        [
            "الخامة رقم",
            "اللوح",
            "القطعة",
            "النوع",
            "س مم",
            "ص مم",
            "العرض مم",
            "الارتفاع مم",
            "السمك مم",
            "دوران بالدرجات",
            "عروق ثابتة",
            "عرض القطع مم",
            "القسم",
        ]
        if ar
        else [
            "Stock ID",
            "Sheet",
            "Piece",
            "Part",
            "X mm",
            "Y mm",
            "Width mm",
            "Height mm",
            "Thickness mm",
            "Rotation deg",
            "Fixed grain",
            "Kerf mm",
            "Bay",
        ]
    )
    for line in data["cost"]["lines"]:
        if line["key"] != "stock":
            continue
        board = line["item"]
        for index, sheet in enumerate(line["layout"], 1):
            for idx, p in enumerate(sheet, 1):
                out.writerow(
                    [
                        board["id"],
                        index,
                        idx,
                        parts[p["part"]][0 if ar else 1],
                        *(p[k] / 10 for k in ("x", "y", "w", "h")),
                        board["thickness_mm"],
                        90 if p["rotated"] else 0,
                        board["grain"],
                        data["cost"]["kerf"] / 10,
                        p.get("bay") or "",
                    ]
                )
    return buf.getvalue().encode("utf-8-sig")


def install(app, connect, language, parts):
    @app.get("/revisions/<int:rid>/<kind>")
    def document(rid, kind):
        with connect() as c:
            row = c.execute(
                "SELECT id,created,payload FROM rule_revisions WHERE id=?", (rid,)
            ).fetchone()
        if not row or kind not in ("quote.pdf", "cuts.csv", "workshop"):
            abort(404)
        data = json.loads(row["payload"])
        lang = language()
        if kind == "quote.pdf":
            content = HTML(string=quote_html(row, data, lang)).write_pdf()
            mime = "application/pdf"
        else:
            if data.get("schema", 0) < 5 or any(
                p["part"] not in data["materials"] for p in data["panels"]
            ):
                abort(
                    409,
                    "احفظ وانشر نسخة بكل الألواح / Publish a revision with all boards linked",
                )
            if kind == "workshop":
                return render_template(
                    "workshop.html",
                    data=data,
                    parts=parts,
                    rid=rid,
                    lang=lang,
                    ar=lang == "ar",
                )
            content = cut_csv(data, parts, lang)
            mime = "text/csv"
        return Response(
            content,
            mimetype=mime,
            headers={
                "Content-Disposition": f'attachment; filename="Aura-{rid}-{lang}-{kind}"'
            },
        )
