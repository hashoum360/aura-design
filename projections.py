"""Orthographic views from a published snapshot, in tenths of a millimetre."""

from decimal import Decimal

COLORS = dict(
    oak="#dcb986", walnut="#91684e", ivory="#fbf4df", graphite="#59646b", sage="#9bb6a1"
)
FINISH = dict(
    oak="بلوط",
    walnut="جوز",
    ivory="عاجي",
    graphite="جرافيت",
    sage="أخضر مريمي",
    matte="مطفي",
    satin="ساتان",
    wood="خشبي",
)


def diagram(data):
    v = data["inputs"]
    if "side" not in v or "rail" not in v:
        return None
    w, h, d, s, t = (v[k] for k in ("width", "height", "depth", "side", "rail"))
    layout = data.get("interior", {})
    settings = layout.get("settings", {})
    rows = layout.get("sections")
    if not rows and layout.get("bay"):
        rows = [dict(layout, width=layout["bay"])] * layout["bays"]
    if not rows:
        rows = [dict(width=w - 2 * s, openings=[h - 2 * t], drawers=0)]
    opts = data.get("options", {})

    def mm(key):
        return int(Decimal(str(opts.get(key, 0))) * 10)

    body = COLORS.get(settings.get("body_color"), "#d9bd98")
    face = COLORS.get(settings.get("front_color"), "#c1d5c8")
    inside = [(0, 0, w, h, body)]
    plan = [(0, 0, w, d, "#fcf8f0")]
    x = s
    for row in rows:
        b = row["width"]
        inside.append((x, t, b, h - 2 * t, "#fcf8f0"))
        plan.append((x - s, 0, s, d, body))
        y = t
        for opening in row["openings"][:-1]:
            y += opening
            inside.append((x, y, b, t, body))
            y += t
        if row.get("rod"):
            length = row["rod_length"]
            diameter = row["diameter"]
            inside.append(
                (
                    x + (b - length) / 2,
                    t + row["rod"] - diameter / 2,
                    length,
                    diameter,
                    "#697b81",
                )
            )
        gap, fh = mm("drawer_gap"), mm("face_height")
        for i in range(row["drawers"]):
            inside.append(
                (x + gap, h - t - (i + 1) * (fh + gap), b - 2 * gap, fh, face)
            )
        x += b + s
    plan.append((w - s, 0, s, d, body))
    exterior = inside.copy()
    leaves = data.get("front", {}).get("leaves", [])
    if not leaves:
        gap = mm("gap")
        for p in data.get("panels", []):
            if p.get("part") == "door":
                leaves = [
                    dict(
                        x=gap + i * (gap + p["depth"]),
                        top=gap,
                        width=p["depth"],
                        height=p["length"],
                    )
                    for i in range(p["qty"])
                ]
    for leaf in leaves:
        exterior.append((leaf["x"], leaf["top"], leaf["width"], leaf["height"], face))
    return dict(
        rows=rows,
        views=[
            ("الواجهة الخارجية", "Front", w, h, exterior),
            ("التقسيم الداخلي", "Interior", w, h, inside),
            ("المسقط الجانبي للهيكل", "Carcass side", d, h, [(0, 0, d, h, body)]),
            ("المسقط الأفقي للهيكل", "Carcass plan", w, d, plan),
        ],
    )
