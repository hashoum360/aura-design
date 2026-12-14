"""Unpriced bilingual catalog and selectable production quantities."""

GROUPS = {
    "prep": ("التقطيع وتجهيز الألواح", "Cutting and preparation"),
    "build": ("التجميع والتركيب", "Assembly and installation"),
    "finish": ("التشطيبات", "Finishing"),
    "delivery": ("الخدمات اللوجستية", "Logistics"),
    "board": ("الألواح", "Boards"),
    "edge": ("شريط الحواف", "Edge tape"),
    "hardware": ("الإكسسوارات", "Hardware"),
    "other": ("خامات أخرى", "Other materials"),
}
EXTRA_UNITS = [
    ("hole", "فتحة", "Hole"),
    ("trip", "نقلة", "Trip"),
    ("floor", "دور", "Floor"),
    ("visit", "زيارة", "Visit"),
    ("percent", "نسبة مئوية", "Percent"),
]
BASES = {
    "legacy": (
        "تقطيع أو لصق أو تجميع حسب الوحدة",
        "Cutting, edging or assembly by unit",
    ),
    "pieces": ("عدد القطع", "Cut pieces"),
    "sheets": ("عدد الألواح المشتراة", "Purchased sheets"),
    "doors": ("عدد الأبواب", "Doors"),
    "hinged": ("الضلف المفصلية", "Hinged leaves"),
    "sliding": ("الضلف الجرارة", "Sliding leaves"),
    "drawers": ("عدد الأدراج", "Drawers"),
    "hinges": ("عدد المفصلات", "Hinges"),
    "perimeter": ("محيط القطع بعد التشذيب", "Trimmed perimeter"),
    "area": ("مساحة وجه واحد لكل القطع", "One face of every cut piece"),
    "lighting": ("طول الإضاءة", "Lighting length"),
    "manual": ("كمية يدوية أو ساعات عمل", "Manual quantity or work hours"),
    "fixed": ("مبلغ ثابت للمنتج", "Fixed per product"),
    "percent": ("نسبة من الخامات", "Percentage of materials"),
}
DEFAULTS = {
    "prep": [
        ("تقطيع الألواح", "Panel cutting", "piece", "pieces"),
        ("لصق شريط الحواف", "Edge banding", "m", "perimeter"),
        ("تخريم المفصلات", "Hinge boring", "hole", "hinges"),
        ("تخريم التجميع", "Assembly drilling", "hole", "manual"),
        ("عمل مجرى الظهر", "Back panel grooving", "m", "manual"),
        ("تفريز CNC", "CNC routing", "m", "manual"),
        ("تقطيع الأشكال الخاصة", "Custom shape cutting", "piece", "manual"),
    ],
    "build": [
        ("تجميع هيكل الدولاب", "Carcass assembly", "set", "fixed"),
        ("تجميع درج", "Drawer assembly", "piece", "drawers"),
        ("تركيب ضلفة مفصلية", "Hinged door fitting", "piece", "hinged"),
        ("تركيب ضلفة جرار", "Sliding door fitting", "piece", "sliding"),
        ("تركيب مفصلة", "Hinge fitting", "piece", "hinges"),
        ("تركيب مجرى درج", "Drawer slide installation", "set", "drawers"),
        ("تركيب إضاءة LED", "LED installation", "m", "lighting"),
        ("تركيب المنتج عند العميل", "On-site installation", "set", "fixed"),
    ],
    "finish": [
        ("دهان دوكو", "Duco painting", "m2", "manual"),
        ("دهان لاكيه", "Lacquer painting", "m2", "manual"),
        ("لصق قشرة طبيعية", "Veneer application", "m2", "manual"),
        ("تركيب مرايا", "Mirror installation", "m2", "manual"),
        ("تركيب زجاج", "Glass installation", "m2", "manual"),
        ("تغليف المنتج", "Product packaging", "set", "fixed"),
    ],
    "delivery": [
        ("تحميل وتنزيل", "Loading and unloading", "trip", "manual"),
        ("نقل المنتج", "Product transport", "trip", "manual"),
        ("رفع المنتج للأدوار", "Carrying upstairs", "floor", "manual"),
        ("معاينة ورفع مقاسات", "Site survey and measurement", "visit", "manual"),
    ],
    "board": [
        ("لوح MDF", "MDF board", "sheet"),
        ("لوح HDF", "HDF board", "sheet"),
        ("لوح ميلامين", "Melamine board", "sheet"),
        ("لوح كونتر", "Blockboard", "sheet"),
        ("لوح أبلكاش", "Plywood", "sheet"),
        ("لوح حبيبي", "Particleboard", "sheet"),
        ("لوح أكريليك", "Acrylic faced board", "sheet"),
        ("لوح ظهر الدولاب", "Wardrobe back board", "sheet"),
    ],
    "edge": [
        ("شريط حواف PVC", "PVC edge tape", "m"),
        ("شريط حواف ABS", "ABS edge tape", "m"),
        ("شريط قشرة طبيعية", "Veneer edging", "m"),
    ],
    "hardware": [
        ("مجرى درج عادي", "Standard drawer slides", "set"),
        ("مجرى درج تلسكوبي", "Telescopic drawer slides", "set"),
        ("مجرى درج مخفي", "Concealed drawer slides", "set"),
        ("مجرى درج سوفت كلوز", "Soft-close drawer slides", "set"),
        ("مفصلة عادية", "Standard hinge", "piece"),
        ("مفصلة هيدروليك", "Hydraulic hinge", "piece"),
        ("مفصلة سوفت كلوز", "Soft-close hinge", "piece"),
        ("مقبض باب", "Door handle", "piece"),
        ("مقبض درج", "Drawer pull", "piece"),
        ("زاوية تجميع", "Assembly bracket", "piece"),
        ("حامل رف", "Shelf pin", "piece"),
        ("ماسورة تعليق", "Clothes rail", "m"),
        ("طقم حوامل الماسورة", "Rail support set", "set"),
        ("مجرى باب جرار", "Sliding door track", "m"),
        ("طقم بكر جرار", "Sliding door roller set", "set"),
        ("شريط إضاءة LED", "LED strip", "m"),
        ("محول إضاءة", "LED driver", "piece"),
        ("مسمار تجميع", "Assembly screw", "piece"),
        ("وصلة ميني فيكس", "Cam connector", "set"),
        ("رجل ضبط", "Adjustable foot", "piece"),
    ],
    "other": [
        ("زجاج", "Glass", "m2"),
        ("مرآة", "Mirror", "m2"),
        ("قشرة طبيعية", "Natural veneer", "m2"),
        ("غراء خشب", "Wood glue", "kg"),
        ("دهان دوكو", "Duco paint", "kg"),
        ("دهان لاكيه", "Lacquer paint", "kg"),
    ],
}


def migrate(c, key):
    c.execute(
        """CREATE TABLE IF NOT EXISTS starter_items(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, category TEXT NOT NULL,
        name_ar TEXT NOT NULL,name_en TEXT NOT NULL,unit TEXT NOT NULL REFERENCES units_of_measure(code),
        basis TEXT NOT NULL,material_id INTEGER REFERENCES materials(id),
        service_id INTEGER REFERENCES manufacturing_services(id),UNIQUE(kind,name_en))"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS service_rules(
       service_id INTEGER PRIMARY KEY REFERENCES manufacturing_services(id),basis TEXT NOT NULL)"""
    )
    c.execute("""CREATE TABLE IF NOT EXISTS service_rate_basis(
        history_id INTEGER PRIMARY KEY REFERENCES service_price_history(id),
        basis TEXT NOT NULL,unit TEXT NOT NULL)""")
    units = {}
    for code, a, e in EXTRA_UNITS:
        c.execute(
            "INSERT OR IGNORE INTO units_of_measure(code,name_ar,name_en,ar_key,en_key) VALUES(?,?,?,?,?)",
            (code, a, e, key(a), key(e)),
        )
        units[code] = c.execute(
            "SELECT code FROM units_of_measure WHERE code=? OR ar_key=? OR en_key=? ORDER BY code=? DESC LIMIT 1",
            (code, key(a), key(e), code),
        ).fetchone()[0]
    existing = {}
    for kind, table in [
        ("service", "manufacturing_services"),
        ("material", "materials"),
    ]:
        existing[kind] = {
            key(name): r[0]
            for r in c.execute(f"SELECT id,name_ar,name_en FROM {table} ORDER BY id")
            for name in r[1:]
        }
    for group, items in DEFAULTS.items():
        for a, e, u, *basis in items:
            kind = "service" if basis else "material"
            ref = existing[kind].get(key(a)) or existing[kind].get(key(e))
            c.execute(
                f"""INSERT OR IGNORE INTO starter_items(kind,category,name_ar,name_en,unit,basis,{kind}_id)
            VALUES(?,?,?,?,?,?,?)""",
                (kind, group, a, e, units.get(u, u), basis[0] if basis else "", ref),
            )


def pending(c, kind):
    return c.execute(
        "SELECT * FROM starter_items WHERE kind=? AND material_id IS NULL AND service_id IS NULL ORDER BY id",
        (kind,),
    ).fetchall()


def link(c, kind, starter, ident, a, e):
    if starter:
        if not c.execute(
            f"UPDATE starter_items SET {kind}_id=? WHERE id=? AND kind=? AND material_id IS NULL AND service_id IS NULL",
            (ident, starter, kind),
        ).rowcount:
            raise ValueError
    else:
        c.execute(
            f"UPDATE starter_items SET {kind}_id=? WHERE kind=? AND material_id IS NULL AND service_id IS NULL AND (name_ar=? OR name_en=? COLLATE NOCASE)",
            (ident, kind, a, e),
        )


def unit_map(c):
    result = {}
    for code, a, e in EXTRA_UNITS:
        result[code] = c.execute(
            "SELECT code FROM units_of_measure WHERE code=? OR ar_key=? OR en_key=? ORDER BY code=? DESC LIMIT 1",
            (code, a.casefold(), e.casefold(), code),
        ).fetchone()[0]
    return result


def allowed(c):
    m = unit_map(c)
    return dict(
        pieces=["piece"],
        sheets=["sheet", "sheet_new", "piece"],
        doors=["piece"],
        hinged=["piece"],
        sliding=["piece"],
        drawers=["piece", "set"],
        hinges=["piece", m["hole"]],
        perimeter=["m"],
        area=["m2"],
        lighting=["m"],
        fixed=["set", "piece"],
        percent=[m["percent"]],
    )


def preview(c, kind, ident):
    items = pending(c, kind)
    selected = next((dict(r) for r in items if str(r["id"]) == ident), None)
    if selected:
        selected.update(id="", length_mm=None, width_mm=None, thickness_mm=None)
    return items, selected
