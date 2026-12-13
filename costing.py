"""Direct cost estimates. Dimensions in tenths of mm, money in piastres."""

from collections import defaultdict

# label, source, required unit
BINDINGS = {
    "hinges": (("المفصلات", "Hinges"), "materials", "piece"),
    "brackets": (("زوايا التجميع", "Brackets"), "materials", "piece"),
    "lighting": (("الإضاءة", "Lighting"), "materials", "m"),
    "tape": (("شريط الحواف", "Edge tape"), "materials", "m"),
    "cut": (("تقطيع لكل قطعة", "Cutting per blank"), "manufacturing_services", "piece"),
    "edging": (
        ("تركيب الحواف لكل متر", "Edging per metre"),
        "manufacturing_services",
        "m",
    ),
    "assembly": (
        ("تجميع طقم واحد", "Assembly per set"),
        "manufacturing_services",
        "set",
    ),
}
UNITS = {
    "piece": ("قطعة", "pc"),
    "set": ("طقم", "set"),
    "m": ("م", "m"),
    "stock": ("لوح", "sheet"),
}


def money(n):
    return f"{n//100}.{n%100:02d}"


def choices(c):
    groups = defaultdict(dict)
    for table in ("materials", "manufacturing_services"):
        category = (
            "JOIN categories k ON k.code=x.category AND k.active=1 AND k.code!='board'"
            if table == "materials"
            else ""
        )
        for row in c.execute(
            f"""SELECT x.id,x.name_ar,x.name_en,x.unit,x.price_minor,x.supplier_id
            FROM {table} x JOIN units_of_measure u ON u.code=x.unit AND u.active=1
            {category} LEFT JOIN suppliers s ON s.id=x.supplier_id
            WHERE x.active=1 AND (x.supplier_id IS NULL OR s.active=1)
            ORDER BY x.id"""
        ):
            groups[table, row["unit"]][str(row["id"])] = dict(row)
    return {key: groups[table, unit] for key, (_, table, unit) in BINDINGS.items()}


def pack(board, blanks, kerf):
    """First fit by descending area. Split each free rectangle into disjoint strips."""
    length, width = board["length_mm"] * 10, board["width_mm"] * 10
    free = []
    sheets = area = 0
    for a, b in sorted(blanks, key=lambda p: p[0] * p[1], reverse=True):
        orientations = [(a, b)] if board["grain"] else [(a, b), (b, a)]
        fit = next(
            (
                (i, x, y)
                for i, (l, w) in enumerate(free)
                for x, y in orientations
                if x <= l and y <= w
            ),
            None,
        )
        if fit is None:
            fit = next(
                (
                    (len(free), x, y)
                    for x, y in orientations
                    if x <= length and y <= width
                ),
                None,
            )
            if fit is None:
                raise ValueError
            sheets += 1
            free.append((length, width))
        index, x, y = fit
        l, w = free.pop(index)
        # Cut across the width, then split the length of the resulting strip.
        if w - y > kerf:
            free.append((l, w - y - kerf))
        if l - x > kerf:
            free.append((l - x - kerf, y))
        area += x * y
    return sheets, area, length * width * sheets


class InvalidBinding(ValueError):
    pass


def estimate(result, form, available, kerf):
    lines = []
    missing = []
    batches = defaultdict(list)
    materials = result["materials"]
    stock = {}
    for panel in result["panels"]:
        key = panel["part"]
        if key not in materials:
            missing.append(key)
            continue
        board = materials[key]
        stock[board["id"]] = board
        batches[board["id"]].extend(
            [(panel["blank_length"], panel["blank_depth"])] * panel["qty"]
        )
    for code, blanks in batches.items():
        board = stock[code]
        count, used, purchased = pack(board, blanks, kerf)
        lines.append(
            dict(
                key="stock",
                item=board,
                unit="stock",
                qty=str(count),
                amount=count * board["price_minor"],
                pieces=len(blanks),
                used=used,
                purchased=purchased,
            )
        )
    amounts = dict(
        result["totals"],
        tape=result["tape"],
        edging=result["tape"],
        cut=sum(p["qty"] for p in result["panels"]),
        assembly=1,
    )
    selected = {}
    for key, (_, table, unit) in BINDINGS.items():
        qty = amounts.get(key, 0)
        code = form.get("cost_" + key)
        if not code:
            if qty and table == "materials":
                missing.append(key)
            continue
        item = available[key].get(code)
        if not item or not qty:
            raise InvalidBinding
        selected[key] = item
        divisor = 10000 if unit == "m" else 1
        amount = (qty * item["price_minor"] + divisor // 2) // divisor
        label = f"{qty//10000}.{qty%10000:04d}" if unit == "m" else str(qty)
        lines.append(dict(key=key, item=item, unit=unit, qty=label, amount=amount))
    return dict(
        lines=lines,
        missing=missing,
        selected=selected,
        kerf=kerf,
        total=sum(line["amount"] for line in lines),
    )


def valid(result, available):
    return all(
        available[key].get(str(item["id"])) == item
        for key, item in result.get("cost", {}).get("selected", {}).items()
    )
