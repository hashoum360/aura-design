"""Exports use published snapshots only."""

import base64, os
from PIL import Image
import costing
from projections import diagram, FINISH
from flask import g
import csv
import json
import io
from io import StringIO

from flask import Response, abort, render_template
from weasyprint import HTML

from costing import money

DETAILS = {
    "company": ("اسم الشركة", "Company"),
    "contact": ("بيانات التواصل بالشركة", "Company contact"),
    "customer": ("اسم العميل", "Customer"),
    "phone": ("هاتف العميل", "Customer phone"),
    "spec": ("الخامات والألوان والمواصفات", "Materials, colours and specifications"),
    "delivery": ("مدة وشروط التسليم", "Delivery terms and lead time"),
    "payment": ("شروط الدفع", "Payment terms"),
}


def public_details(form):
    fields = {"quote_" + k: form.get("quote_" + k, "").strip() for k in DETAILS}
    if any(len(v) > 180 for v in fields.values()):
        raise ValueError
    return fields


def logo():
    path = os.getenv("AURA_LOGO_PNG")
    if not path:
        return ""
    with Image.open(path, formats=["PNG"]) as img:
        if max(img.size) > 2048:
            raise ValueError
        img.thumbnail((400, 160))
        out = io.BytesIO()
        img.convert("RGBA").save(out, "PNG")
        return base64.b64encode(out.getvalue()).decode("ascii")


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
        public=data.get("public", {}),
        photo=data.get("photo",""),
        details=DETAILS,
        logo=data.get("logo", ""),
        drawing=diagram(data),
        tax=money(data["pricing"]["tax"]) if "tax" in data["pricing"] else None,
        gross=money(data["pricing"].get("gross", 0)),
        vat=data["pricing"].get("inputs", {}).get("vat"),
        finishes=[
            FINISH[k] if lang == "ar" else k.title()
            for key in ("body_color", "front_color", "finish")
            if (k := data.get("interior", {}).get("settings", {}).get(key)) in FINISH
        ],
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
        if not row or kind not in (
            "quote.pdf",
            "cuts.csv",
            "workshop",
            "order.pdf",
            "cost.pdf",
        ):
            abort(404)
        data = json.loads(row["payload"])
        lang = language()
        if kind == "cost.pdf" and g.user["role"] != "admin":
            abort(403)
        if kind == "quote.pdf":
            content = HTML(string=quote_html(row, data, lang)).write_pdf()
            mime = "application/pdf"
        elif kind in ("order.pdf", "cost.pdf"):
            if not data.get("cost") or not data.get("pricing"):
                abort(409)
            order = kind == "order.pdf"
            if order and (
                data.get("schema", 0) < 5
                or any(p["part"] not in data["materials"] for p in data["panels"])
            ):
                abort(409)
            html = render_template(
                "report.html",
                data=data,
                result=data,
                number=rid,
                rid=rid,
                lang=lang,
                ar=lang == "ar",
                i=0 if lang == "ar" else 1,
                parts=parts,
                order=order,
                drawing=diagram(data) if order else None,
                units=costing.UNITS,
                bindings=costing.BINDINGS,
                money=money,
                issued=row["created"][:10],
            )
            content = HTML(string=html).write_pdf()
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
