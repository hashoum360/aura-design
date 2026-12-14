"""Direct cost estimates. Dimensions in tenths of mm, money in piastres."""

from collections import defaultdict
import re
import catalog

# label, source, required unit
BINDINGS = {
    "tracks": (("مسارا الجرار", "Sliding tracks"), "materials", "m"),
    "rollers": (("طقم بكر لكل ضلفة", "Rollers per leaf"), "materials", "set"),
    "rods": (("ماسورة تعليق", "Clothes rail"), "materials", "m"),
    "supports": (("طقم حوامل لكل ماسورة", "Support set per rail"), "materials", "set"),
    "slides": (("مجاري الأدراج", "Drawer slides"), "materials", "set"),
    "hinges": (("المفصلات", "Hinges"), "materials", "piece"),
    "brackets": (("زوايا التجميع", "Brackets"), "materials", "piece"),
    "lighting": (("الإضاءة", "Lighting"), "materials", "m"),
    "tape": (("شريط الحواف", "Edge tape"), "materials", "m"),
    "cut": (("تقطيع لكل قطعة", "Cutting per blank"), "manufacturing_services", "piece"),
    "edging": (
        ("أجرة لصق الشريط لكل متر", "Edge banding labour per metre"),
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
    extras = {}
    for row in c.execute(
        """SELECT s.id,s.name_ar,s.name_en,s.price_minor,s.unit,r.basis,u.name_ar AS unit_ar,u.name_en AS unit_en FROM manufacturing_services s JOIN service_rules r ON r.service_id=s.id JOIN units_of_measure u ON u.code=s.unit WHERE s.active=1 AND u.active=1 AND r.basis!='legacy' ORDER BY s.id"""
    ):
        extras[str(row["id"])] = dict(row, label=list(catalog.BASES[row["basis"]]))
    for table in ("materials", "manufacturing_services"):
        category = (
            "JOIN categories k ON k.code=x.category AND k.active=1 AND k.code!='board'"
            if table == "materials"
            else ""
        )
        for row in c.execute(f"""SELECT x.id,x.name_ar,x.name_en,x.unit,x.price_minor
            FROM {table} x JOIN units_of_measure u ON u.code=x.unit AND u.active=1
            {category}
            WHERE x.active=1
            ORDER BY x.id"""):
            if table == "manufacturing_services" and str(row["id"]) in extras:
                continue
            groups[table, row["unit"]][str(row["id"])] = dict(row)
    return dict(
        {key: groups[table, unit] for key, (_, table, unit) in BINDINGS.items()},
        extras=extras,
    )


def pack(board, blanks, kerf, layout=None):
    """Keep the least sheet count across two sort orders and both split axes."""
    area_order = sorted(blanks, key=lambda p: p[0] * p[1], reverse=True)
    long_order = sorted(area_order, key=lambda p: max(p[:2]), reverse=True)
    best = None
    for order in (area_order, long_order):
        for vertical in (False, True):
            sheets = []
            trial = _trial(board, order, kerf, vertical, sheets)
            if best is None or trial < best:
                best = trial
                if layout is not None:
                    layout[:] = sheets
    return best


def _trial(board, blanks, kerf, vertical, layout=None):
    length, width = board["length_mm"] * 10, board["width_mm"] * 10
    free = []
    sheets = area = 0
    for a, b, *label in blanks:
        orientations = [(a, b)] if board["grain"] else [(a, b), (b, a)]
        fit = next(
            (
                (i, x, y)
                for i, (l, w, *_) in enumerate(free)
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
            free.append((length, width, 0, 0, sheets - 1))
            if layout is not None:
                layout.append([])
        index, x, y = fit
        l, w, left, top, sheet = free.pop(index)
        if layout is not None:
            layout[sheet].append(
                dict(
                    part=label[0] if label else "",
                    bay=label[1] if len(label) > 1 else None,
                    x=left,
                    y=top,
                    w=x,
                    h=y,
                    rotated=x != a,
                )
            )
        # Keep the two remnants disjoint and deduct kerf on each split.
        if w - y > kerf:
            free.append(
                (x if vertical else l, w - y - kerf, left, top + y + kerf, sheet)
            )
        if l - x > kerf:
            free.append(
                (l - x - kerf, w if vertical else y, left + x + kerf, top, sheet)
            )
        area += x * y
    return sheets, area, length * width * sheets


class InvalidBinding(ValueError):
    pass


def extra_services(result, form, available, lines, missing):
    from decimal import Decimal, ROUND_HALF_UP

    selected = {}
    panels = result["panels"]
    doors = sum(p["qty"] for p in panels if p["part"] == "door")
    sliding = result.get("front", {}).get("mode") == "sliding"
    trim = 2 * result.get("inputs", {}).get("trim", 0)
    material_cost = sum(
        r["amount"]
        for r in lines
        if r["key"] == "stock" or BINDINGS[r["key"]][1] == "materials"
    )
    quantities = {
        "pieces": sum(p["qty"] for p in panels),
        "sheets": sum(int(r["qty"]) for r in lines if r["key"] == "stock"),
        "doors": doors,
        "sliding": doors if sliding else 0,
        "hinged": 0 if sliding else doors,
        "drawers": result.get("interior", {}).get("total_drawers", 0),
        "hinges": result["totals"].get("hinges", 0),
        "lighting": Decimal(result["totals"].get("lighting", 0)) / 10000,
        "fixed": 1,
        "percent": Decimal(material_cost) / 100,
    }
    for field in form:
        if not field.startswith("extra_") or not form.get(field):
            continue
        code = field[6:]
        service = available.get("extras", {}).get(code)
        if not service:
            raise InvalidBinding
        basis = service["basis"]
        raw = ""
        if basis == "manual":
            raw = form.get("qty_" + code, "")
            if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,4})?", raw):
                raise InvalidBinding
            qty = Decimal(raw)
            if service["unit"] in (
                "piece",
                "set",
                "sheet",
                "hole",
                "trip",
                "floor",
                "visit",
            ) and qty != int(qty):
                raise InvalidBinding
        elif basis == "perimeter":
            qty = Decimal(sum(p["perimeter"] * p["qty"] for p in panels)) / 10000
        elif basis == "area":
            qty = (
                Decimal(
                    sum(
                        (p["blank_length"] - trim)
                        * (p["blank_depth"] - trim)
                        * p["qty"]
                        for p in panels
                    )
                )
                / 100000000
            )
        else:
            qty = Decimal(quantities[basis])
        if (
            basis == "percent"
            and missing
            or basis == "sheets"
            and any(p["part"] not in result["materials"] for p in panels)
        ):
            raise InvalidBinding
        if qty <= 0 and basis != "percent":
            raise InvalidBinding
        amount = qty * service["price_minor"] / (100 if basis == "percent" else 1)
        selected[code] = dict(item=service, manual=raw)
        lines.append(
            dict(
                key="extra",
                item=service,
                qty=format(qty, "f"),
                unit=service["unit"],
                amount=int(amount.to_integral_value(rounding=ROUND_HALF_UP)),
            )
        )
    return selected


def estimate(result, form, available, kerf):
    lines = []
    missing = []
    batches = defaultdict(list)
    materials = result["materials"]
    stock = {}
    for panel in result["panels"]:
        key = panel["part"]
        if key not in materials:
            if key not in missing:
                missing.append(key)
            continue
        board = materials[key]
        stock[board["id"]] = board
        batches[board["id"]].extend(
            [
                (panel["blank_length"], panel["blank_depth"], key, bay)
                for bay in panel.get("destinations", [None] * panel["qty"])
            ]
        )
    for code, blanks in batches.items():
        board = stock[code]
        layout = []
        count, used, purchased = pack(board, blanks, kerf, layout)
        lines.append(
            dict(
                key="stock",
                item=board,
                unit="stock",
                qty=str(count),
                amount=count * board["price_minor"],
                pieces=len(blanks),
                layout=layout,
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
    extras = extra_services(result, form, available, lines, missing)
    return dict(
        extras=extras,
        lines=lines,
        missing=missing,
        selected=selected,
        kerf=kerf,
        total=sum(line["amount"] for line in lines),
    )


def valid(result, available):
    return all(
        available["extras"].get(code) == entry["item"]
        for code, entry in result.get("cost", {}).get("extras", {}).items()
    ) and all(
        available[key].get(str(item["id"])) == item
        for key, item in result.get("cost", {}).get("selected", {}).items()
    )


class InvalidPrice(ValueError):
    pass


def hundredths(raw):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", raw):
        raise InvalidPrice
    whole, _, fraction = raw.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def pricing(cost, form):
    """Calculate a pre-tax selling price with one final half-up rounding."""
    inputs = {
        k: form.get(k, "") for k in ("transport", "expenses", "method", "rate", "vat")
    }
    fees = [hundredths(inputs[k] or "0") for k in ("transport", "expenses")]
    mode = inputs["method"]
    vat = hundredths(inputs["vat"] or "0")
    if vat > 10000:
        raise InvalidPrice
    result = dict(inputs=inputs, transport=fees[0], expenses=fees[1])
    if mode or inputs["rate"]:
        rate = hundredths(inputs["rate"])
        if mode not in ("margin", "markup") or (mode == "margin" and rate >= 10000):
            raise InvalidPrice
    if cost["missing"]:
        return result
    base = cost["total"] + sum(fees)
    result["base"] = base
    if mode:
        denominator = 10000 - rate if mode == "margin" else 10000
        profit = (base * rate + denominator // 2) // denominator
        result.update(profit=profit, sale=base + profit)
        if inputs["vat"]:
            tax = (result["sale"] * vat + 5000) // 10000
            result.update(tax=tax, gross=result["sale"] + tax)
    return result
