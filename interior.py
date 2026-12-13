"""Configurable wardrobe bays. Geometry uses tenths of a millimetre from top left front."""

import re

FIELDS = {
    "bays": ("عدد الأقسام المتساوية", "Equal bays"),
    "shelves": ("أرفف لكل قسم", "Shelves per bay"),
    "drawers": ("أدراج لكل قسم", "Drawers per bay"),
    "face_height": ("ارتفاع واجهة الدرج", "Drawer face height"),
    "drawer_gap": ("فاصل الواجهات", "Face gap"),
    "box_height": ("ارتفاع جانب الصندوق", "Box side height"),
    "box_depth": ("عمق الصندوق", "Box depth"),
    "wall": ("سمك جدار الصندوق", "Box wall thickness"),
    "floor": ("سمك قاع الدرج", "Bottom thickness"),
    "slide": ("خلوص المجرى لكل جانب", "Slide clearance per side"),
}
PARTS = {
    "divider": ("الفواصل", "Dividers"),
    "shelf": ("الأرفف", "Shelves"),
    "face": ("واجهات الأدراج", "Drawer faces"),
    "box_side": ("جوانب الدرج", "Drawer sides"),
    "box_end": ("مقدمة ومؤخرة الصندوق", "Box ends"),
    "bottom": ("قيعان الأدراج", "Drawer bottoms"),
}


class InvalidInterior(ValueError):
    pass


def build(result, opts, num, extra, panels, totals, data, tenths):
    v = result["inputs"]
    w, h, d, s, t, e = (
        v[k] for k in ("width", "height", "depth", "side", "rail", "edge")
    )
    n = num("bays") if "bays" in opts else 1
    shelves = num("shelves") if "shelves" in opts else 0
    drawers = num("drawers") if "drawers" in opts else 0
    if n > 12:
        raise InvalidInterior
    custom = {}
    sections = []
    for i in range(1, n + 1):
        section = {}
        for field, default, limit in (
            ("shelves", shelves, 24),
            ("drawers", drawers, 12),
        ):
            key = f"bay_{i}_{field}"
            raw = data.get(key, "")
            if raw:
                if not re.fullmatch(r"[0-9]{1,2}", raw) or int(raw) > limit:
                    raise InvalidInterior
                custom[key] = raw
            section[field] = int(raw) if raw else default
        key = f"bay_{i}_rod"
        if data.get(key):
            custom[key] = data[key]
            section["rod"] = tenths(data[key])
        sections.append(section)
    num_shelves = sum(row["shelves"] for row in sections)
    count = sum(row["drawers"] for row in sections)
    clear = h - 2 * t
    bay, remainder = divmod(w - (n + 1) * s, n)
    if (
        remainder
        or bay <= 0
        or n > 12
        or shelves > 24
        or drawers > 12
        or num_shelves + 6 * count > 360
    ):
        raise InvalidInterior

    def edged(key, length, qty, thickness, formula):
        extra(key, length, d, thickness, qty, formula)
        panels[key]["blank_depth"] -= e
        if e:
            result["tape"] += length * qty

    if n > 1:
        edged("divider", clear, n - 1, s, "H − 2T")
        if "lights" in opts:
            run = bay - 2 * num("offset")
            if run <= 0:
                raise InvalidInterior
            totals["lighting"] = n * run * num("lights")
    if num_shelves:
        edged("shelf", bay, num_shelves, t, "(W − (N+1)S) / N")
    stack = 0
    if count or opts.keys() & (FIELDS.keys() - {"bays", "shelves", "drawers"}):
        if not count:
            raise InvalidInterior
        fh, g, bh, depth, wall, floor, slide = (
            num(k)
            for k in (
                "face_height",
                "drawer_gap",
                "box_height",
                "box_depth",
                "wall",
                "floor",
                "slide",
            )
        )
        outer = bay - 2 * slide
        face = bay - 2 * g

        if (
            not g
            or not slide
            or face <= 2 * e
            or fh <= 2 * e
            or outer <= 2 * wall
            or depth <= 2 * wall
            or depth + t > d
            or bh + floor > fh
        ):
            raise InvalidInterior

        extra("face", face, fh, t, count, "B − 2G")
        panels["face"]["blank_length"] -= 2 * e
        panels["face"]["blank_depth"] -= 2 * e
        if e:
            result["tape"] += 2 * (face + fh) * count
        extra("box_side", depth, bh, wall, 2 * count, "Dbox")
        extra("box_end", outer - 2 * wall, bh, wall, 2 * count, "B − 2C − 2P")
        extra("bottom", outer, depth, floor, count, "B − 2C")
        totals["slides"] = count

    rods = sum("rod" in row for row in sections)
    if rods:
        diameter = tenths(data.get("rod_diameter", ""))
        inset = tenths(data.get("rod_inset", ""))
        if diameter <= 0 or diameter >= d or bay <= 2 * inset:
            raise InvalidInterior
        custom.update(rod_diameter=data["rod_diameter"], rod_inset=data["rod_inset"])
        totals.update(rods=rods * (bay - 2 * inset), supports=rods)
    for row in sections:
        qty = row["drawers"]
        stack = qty * (fh + g) + g if qty else 0
        gaps = row["shelves"] + 1
        space = clear - stack - row["shelves"] * t
        if space < gaps:
            raise InvalidInterior
        row.update(
            stack=stack,
            openings=[space // gaps + int(j < space % gaps) for j in range(gaps)],
        )
        if "rod" in row:
            center = row["rod"]
            if 2 * center <= diameter or 2 * (row["openings"][0] - center) <= diameter:
                raise InvalidInterior
            row.update(diameter=diameter, rod_length=bay - 2 * inset)
    for key, allowed in [
        ("body_color", ("oak", "walnut", "ivory", "graphite", "sage")),
        ("front_color", ("oak", "walnut", "ivory", "graphite", "sage")),
        ("finish", ("matte", "satin", "wood")),
    ]:
        if data.get(key):
            if data[key] not in allowed:
                raise InvalidInterior
            custom[key] = data[key]
    result["interior"] = dict(
        bays=n,
        bay=bay,
        shelves=shelves,
        drawers=drawers,
        openings=sections[0]["openings"],
        stack=sections[0]["stack"],
        sections=sections,
        settings=custom,
        total_shelves=num_shelves,
        total_drawers=count,
        rods=rods,
    )
