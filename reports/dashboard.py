"""Build a private Aura dashboard on the local Metabase instance."""

import getpass
import json
import sys
import webbrowser
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler

BASE = "http://127.0.0.1:3000"
NAME = "Aura Furniture — Executive Dashboard"
TAG = "Aura reporting snapshots v1"
HEADERS = {"Content-Type": "application/json"}


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = build_opener(ProxyHandler({}), LocalOnly())


def api(path, payload=None, method=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = Request(BASE + "/api/" + path, body, HEADERS, method=method)
    try:
        with client.open(req, timeout=90) as response:
            return json.loads(response.read() or "null")
    except HTTPError as exc:
        raise SystemExit(
            f"{path} returned HTTP {exc.code}. Check your login, permissions and Metabase version."
        ) from None
    except URLError as exc:
        raise SystemExit(f"Check the local Metabase service: {exc.reason}") from None


orders = " FROM sales_orders WHERE deleted_at IS NULL AND status <> 'cancelled'"
jobs = " FROM production_jobs WHERE deleted_at IS NULL AND status IN ('pending','in_progress')"
stock = " FROM raw_items r LEFT JOIN stock_on_hand s ON s.item_id=r.id WHERE r.deleted_at IS NULL"
cards = [
    (
        "Gross orders · EGP",
        "scalar",
        (0, 0, 6, 3),
        "SELECT ROUND(COALESCE(SUM(sales_amount),0),2) AS gross_egp" + orders,
    ),
    (
        "Payments recorded · EGP",
        "scalar",
        (6, 0, 6, 3),
        "SELECT ROUND(COALESCE(SUM(amount),0),2) AS payments_egp FROM sales_payments WHERE deleted_at IS NULL",
    ),
    (
        "Raw stock value · EGP",
        "scalar",
        (12, 0, 6, 3),
        "SELECT ROUND(COALESCE(SUM(s.qty_on_hand*r.avg_cost),0),2) AS value_egp"
        + stock,
    ),
    ("Active jobs", "scalar", (18, 0, 6, 3), "SELECT COUNT(*) AS jobs" + jobs),
    (
        "Gross orders by month · EGP",
        "line",
        (0, 3, 12, 7),
        "SELECT order_month AS month, ROUND(SUM(sales_amount),2) AS gross_egp"
        + orders
        + " AND order_month IS NOT NULL GROUP BY order_month ORDER BY order_month",
    ),
    (
        "Material price history · EGP",
        "line",
        (12, 3, 12, 7),
        """SELECT p.recorded_at AS recorded, m.name_ar AS material, ROUND(p.price_minor/100.0,2) AS price_egp
 FROM price_history p JOIN materials m ON m.id=p.material_id
 WHERE 1=1 [[AND m.name_ar={{material}}]] ORDER BY p.recorded_at,p.rowid""",
    ),
    (
        "Overdue jobs",
        "table",
        (0, 10, 12, 6),
        """SELECT job_no, product_name, target_date,
 CAST(julianday(date('now','localtime'))-julianday(date(target_date)) AS INTEGER) AS days_late"""
        + jobs
        + " AND date(target_date)<date('now','localtime') ORDER BY days_late DESC",
    ),
    (
        "Below minimum stock",
        "table",
        (12, 10, 12, 6),
        "SELECT r.name AS material,r.unit,COALESCE(s.qty_on_hand,0) AS available,r.min_stock,r.min_stock-COALESCE(s.qty_on_hand,0) AS shortage"
        + stock
        + " AND r.is_active=1 AND COALESCE(s.qty_on_hand,0)<r.min_stock ORDER BY shortage DESC",
    ),
    (
        "Active material prices · EGP",
        "table",
        (0, 16, 24, 6),
        "SELECT name_ar AS material,unit,ROUND(price_minor/100.0,2) AS price_egp FROM materials WHERE active=1 ORDER BY price_minor DESC",
    ),
]


def items(folder):
    response = api(f"collection/{folder}/items")
    if response["total"] != len(response["data"]):
        raise SystemExit("Collection listing incomplete. No further changes.")
    return response["data"]


def find(rows, name, model):
    matches = [x for x in rows if x["name"] == name and x["model"] == model]
    if len(matches) > 1:
        raise SystemExit(f"Ambiguous name: {name}")
    return matches[0]["id"] if matches else None


def build():
    personal = api("user/current")["personal_collection_id"]
    if not personal:
        raise SystemExit("A personal collection is required.")
    dbs = api("database")["data"]
    ids = []
    for key in ("auraerp", "auradesign"):
        matches = [
            x["id"]
            for x in dbs
            if "".join(x["name"].lower().split()) == key and x["engine"] == "sqlite"
        ]
        if len(matches) != 1:
            raise SystemExit(f"Expected one SQLite database matching {key}.")
        ids.extend(matches)
    queries = []
    for i, (name, display, pos, sql) in enumerate(cards):
        tags = {}
        if i == 5:
            tags["material"] = {
                "id": "aura-material",
                "name": "material",
                "display-name": "Material",
                "type": "text",
            }
        q = dict(
            database=ids[int(i in (5, 8))],
            type="native",
            native={"query": sql, "template-tags": tags},
        )
        result = api("dataset", q)
        if result.get("status") != "completed":
            raise SystemExit(f'Check {name}: {result.get("error")}')
        print("Checked", name)
        queries.append(q)
    folder = find(items(personal), TAG, "collection")
    if not folder:
        folder = api("collection", dict(name=TAG, parent_id=personal))["id"]
    rows = items(folder)
    did = find(rows, NAME, "dashboard")
    if not did:
        did = api(
            "dashboard",
            dict(
                name=NAME,
                collection_id=folder,
                description=TAG + " · All dates. Credits and refunds excluded.",
            ),
        )["id"]
    path = f"dashboard/{did}"
    dashboard = api(path)
    if not (dashboard.get("description") or "").startswith(TAG):
        raise SystemExit(
            "Existing dashboard has a different description. Leaving it unchanged."
        )
    link = f"{BASE}/dashboard/{did}"
    if dashboard["dashcards"]:
        print("Existing dashboard preserved.", link)
        return link
    layout = []
    for i, (name, display, (x, y, w, h), sql) in enumerate(cards):
        cid = find(rows, name, "card")
        settings = {}
        if i == 4:
            settings = {"graph.dimensions": ["month"], "graph.metrics": ["gross_egp"]}
        if i == 5:
            settings = {
                "graph.dimensions": ["recorded", "material"],
                "graph.metrics": ["price_egp"],
            }
        if i in (6, 7):
            field = "days_late" if i == 6 else "shortage"
            settings = {
                "table.column_formatting": [
                    {
                        "columns": [field],
                        "type": "single",
                        "operator": ">",
                        "value": 0,
                        "color": "#ED6E6E",
                        "highlight_row": True,
                    }
                ]
            }
        if not cid:
            cid = api(
                "card",
                dict(
                    name=name,
                    collection_id=folder,
                    description=TAG,
                    dataset_query=queries[i],
                    display=display,
                    visualization_settings=settings,
                ),
            )["id"]
        elif api(f"card/{cid}").get("description") != TAG:
            raise SystemExit(f"Existing question conflict: {name}")
        mapping = []
        if i == 5:
            mapping = [
                {
                    "parameter_id": "material",
                    "card_id": cid,
                    "target": ["variable", ["template-tag", "material"]],
                }
            ]
        layout.append(
            dict(
                id=-1 - i,
                card_id=cid,
                row=y,
                col=x,
                size_x=w,
                size_y=h,
                parameter_mappings=mapping,
                visualization_settings={},
            )
        )
    params = [
        dict(
            id="material",
            name="Material",
            slug="material",
            type="string/=",
            sectionId="string",
        )
    ]
    if api(path)["dashcards"]:
        raise SystemExit("Dashboard changed. Rerun to check.")
    api(path, dict(dashcards=layout, parameters=params), "PUT")
    if len(api(path)["dashcards"]) != 9:
        raise SystemExit("Check dashboard layout: " + link)
    print("Created", link)
    return link


if __name__ == "__main__":
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal.")
    email = input("Metabase email: ").strip()
    HEADERS["X-Metabase-Session"] = api(
        "session", dict(username=email, password=getpass.getpass("Metabase password: "))
    )["id"]
    try:
        link = build()
    finally:
        api("session", method="DELETE")
    webbrowser.open(link.replace("127.0.0.1", "localhost"))
