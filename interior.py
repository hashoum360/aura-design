"""Configurable wardrobe bays. Geometry uses tenths of a millimetre from top left front."""

import re

FIELDS = {
    "bays": ("عدد الأقسام", "Bay count"),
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
    available = w - (n + 1) * s
    pending = []
    for index, row in enumerate(sections, 1):
        key = f"bay_{index}_width"
        if data.get(key):
            row["width"] = tenths(data[key])
            custom[key] = data[key]
            available -= row["width"]
        else:
            pending.append(row)
    if pending:
        width, rem = divmod(available, len(pending))
        if rem and len(pending) == n:
            raise InvalidInterior
        for j, row in enumerate(pending):
            row["width"] = width + int(j < rem)
    elif available:
        raise InvalidInterior
    if (
        min(row["width"] for row in sections) <= 0
        or shelves > 24
        or drawers > 12
        or num_shelves + 6 * count > 360
    ):
        raise InvalidInterior

    if n > 1:
        extra("divider", clear, d, s, n - 1, "H − 2T")
        panels["divider"]["blank_depth"] -= e
        if e:
            result["tape"] += clear * (n - 1)
    if "lights" in opts:
        runs = [row["width"] - 2 * num("offset") for row in sections]
        if min(runs) <= 0:
            raise InvalidInterior
        totals["lighting"] = sum(runs) * num("lights")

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
        if (
            not g
            or not slide
            or fh <= 2 * e
            or depth <= 2 * wall
            or depth + t > d
            or bh + floor > fh
        ):
            raise InvalidInterior
        totals["slides"] = count

    rods = sum("rod" in row for row in sections)
    if rods:
        diameter = tenths(data.get("rod_diameter", ""))
        inset = tenths(data.get("rod_inset", ""))
        if diameter <= 0 or diameter >= d:
            raise InvalidInterior
        custom.update(rod_diameter=data["rod_diameter"], rod_inset=data["rod_inset"])
        totals.update(rods=0, supports=rods)

    # Group identical blanks but preserve the destination of each individual piece.
    grouped = {}

    def part(
        key, length, width, thickness, quantity, formula, bay_number, edges=(0, 0)
    ):
        signature = (key, length, width)
        if signature not in grouped:
            extra(key, length, width, thickness, 0, formula)
            panel = panels.pop(key)
            panel["blank_length"] -= edges[0] * e
            panel["blank_depth"] -= edges[1] * e
            panel["destinations"] = []
            grouped[signature] = panel
        panel = grouped[signature]
        panel["qty"] += quantity
        panel["destinations"].extend([bay_number] * quantity)
        if e:
            result["tape"] += quantity * (edges[0] * width + edges[1] * length)

    for index, row in enumerate(sections, 1):
        bay = row["width"]
        qty = row["drawers"]
        stack = qty * (fh + g) + g if qty else 0
        gaps = row["shelves"] + 1
        space = clear - stack - row["shelves"] * t
        if space < gaps:
            raise InvalidInterior
        key = f"bay_{index}_heights"
        raw = data.get(key, "").strip()
        if raw:
            openings = [
                tenths(value.strip()) for value in raw.replace("،", ",").split(",")
            ]
            if len(openings) != gaps - 1:
                raise InvalidInterior
            openings.append(space - sum(openings))
            if min(openings) <= 0:
                raise InvalidInterior
            custom[key] = raw
        else:
            openings = [space // gaps + int(j < space % gaps) for j in range(gaps)]
        row.update(stack=stack, openings=openings)
        if "rod" in row:
            center = row["rod"]
            if (
                bay <= 2 * inset
                or 2 * center <= diameter
                or 2 * (openings[0] - center) <= diameter
            ):
                raise InvalidInterior
            row.update(diameter=diameter, rod_length=bay - 2 * inset)
            totals["rods"] += row["rod_length"]
        if row["shelves"]:
            part("shelf", bay, d, t, row["shelves"], "B", index, (0, 1))
        if qty:
            outer = bay - 2 * slide
            face = bay - 2 * g
            if face <= 2 * e or outer <= 2 * wall:
                raise InvalidInterior
            part("face", face, fh, t, qty, "B − 2G", index, (2, 2))
            part("box_side", depth, bh, wall, 2 * qty, "Dbox", index)
            part("box_end", outer - 2 * wall, bh, wall, 2 * qty, "B − 2C − 2P", index)
            part("bottom", outer, depth, floor, qty, "B − 2C", index)
    panels.update(grouped)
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
        bay=sections[0]["width"],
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
