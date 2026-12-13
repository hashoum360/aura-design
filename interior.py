"""Uniform wardrobe bays. Geometry uses tenths of a millimetre from top left front."""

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


def build(result, opts, num, extra, panels, totals):
    v = result["inputs"]
    w, h, d, s, t, e = (
        v[k] for k in ("width", "height", "depth", "side", "rail", "edge")
    )
    n = num("bays") if "bays" in opts else 1
    shelves = num("shelves") if "shelves" in opts else 0
    drawers = num("drawers") if "drawers" in opts else 0
    clear = h - 2 * t
    bay, remainder = divmod(w - (n + 1) * s, n)
    if (
        remainder
        or bay <= 0
        or n > 12
        or shelves > 24
        or drawers > 12
        or n * (shelves + 6 * drawers) > 360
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
    if shelves:
        edged("shelf", bay, n * shelves, t, "(W − (N+1)S) / N")
    stack = 0
    if opts.keys() & (FIELDS.keys() - {"bays", "shelves"}):
        if not drawers:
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
        stack = drawers * (fh + g) + g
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
        count = n * drawers
        extra("face", face, fh, t, count, "B − 2G")
        panels["face"]["blank_length"] -= 2 * e
        panels["face"]["blank_depth"] -= 2 * e
        if e:
            result["tape"] += 2 * (face + fh) * count
        extra("box_side", depth, bh, wall, 2 * count, "Dbox")
        extra("box_end", outer - 2 * wall, bh, wall, 2 * count, "B − 2C − 2P")
        extra("bottom", outer, depth, floor, count, "B − 2C")
        totals["slides"] = count
    space = clear - stack - shelves * t
    if space <= 0:
        raise InvalidInterior
    result["interior"] = dict(
        bays=n,
        bay=bay,
        shelves=shelves,
        drawers=drawers,
        stack=stack,
        openings=[
            space // (shelves + 1) + int(i < space % (shelves + 1))
            for i in range(shelves + 1)
        ],
    )
