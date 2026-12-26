"""Commerce rules. Every guardrail lives here, so every client gets it."""
import hashlib, json, math, os, secrets, sqlite3, time
from pydantic import BaseModel

load = lambda n: json.load(open(os.path.join(os.path.dirname(__file__), "data", n)))
# Restaurant descriptions are dropped at load: injected text never reaches a model.
R = {r["id"]: {k: v for k, v in r.items() if k != "description"} for r in load("restaurants.json")}
D = {d["id"]: d for d in load("dishes.json")}
db = sqlite3.connect(os.getenv("DB", "twiggy.db"), isolation_level=None, check_same_thread=False)
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, token TEXT UNIQUE, profile TEXT);
CREATE TABLE IF NOT EXISTS cart(user_id INT, dish_id TEXT, qty INT, PRIMARY KEY(user_id,dish_id));
CREATE TABLE IF NOT EXISTS conf(id TEXT PRIMARY KEY, user_id INT, hash TEXT, expires REAL, used INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, user_id INT, items TEXT, total INT, created REAL, cancelled INT DEFAULT 0);
""")
TTL, STEP, LIMIT = 300, int(os.getenv("SIM_STEP", "30")), 2000
STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
norm = lambda a: {"nut": "tree_nut", "milk": "dairy", "soya": "soy", "wheat": "gluten"}.get(
    k := a.strip().lower().replace(" ", "_").replace("-", "_").rstrip("s"), k)

class Dish(BaseModel):
    id: str; restaurant_id: str; name: str; veg_type: str; jain_friendly: bool
    spice_level: int; allergens: list[str]; price: int; rating: float; eta_minutes: int
class Restaurant(BaseModel):
    id: str; name: str; cuisine: str; rating: float; is_open: bool; dishes: list[Dish]
class Line(BaseModel):
    dish_id: str; name: str; qty: int; price: int
class Cart(BaseModel):
    restaurant_id: str | None; items: list[Line]; total: int
class Preview(Cart):
    confirmation_id: str; expires_in_seconds: int; over_profile_budget: bool; needs_high_value_confirmation: bool
class Order(BaseModel):
    order_id: str; status: str; total: int; items: list[Line]

def create_user(p: dict) -> str:
    diet = str(p.get("diet", "")).lower().replace("-", "")
    city = str(p.get("city", "")).strip().lower()
    city = {"bangalore": "bengaluru", "bombay": "mumbai"}.get(city, city)
    pts = [r for r in R.values() if r["city"].lower() == city]
    if diet not in ("veg", "jain", "eggetarian", "nonveg") or not pts:
        raise ValueError("invalid diet or city")
    prof = {"diet": diet, "city": city, "budget": int(p.get("budget") or 500),
            "allergens": [norm(a) for a in p.get("allergens", [])],
            "lat": sum(r["lat"] for r in pts) / len(pts), "lng": sum(r["lng"] for r in pts) / len(pts)}
    token = secrets.token_urlsafe(32)
    db.execute("INSERT INTO users(token,profile) VALUES(?,?)", (sha(token), json.dumps(prof)))
    return token

def user(token: str):
    row = db.execute("SELECT id,profile FROM users WHERE token=?", (sha(token),)).fetchone()
    return (row[0], json.loads(row[1])) if row else None

def eta(d, p):
    r = R[d["restaurant_id"]]
    x = math.radians(r["lng"] - p["lng"]) * math.cos(math.radians(p["lat"]))
    km = 6371 * math.hypot(x, math.radians(r["lat"] - p["lat"]))
    return round(d["prep_minutes"] + km * 3)  # 3 min per km

def unsafe(d, p) -> str | None:
    bad = {norm(a) for a in d["allergens"]} | ({"egg"} if d["veg_type"] == "egg" else set())
    if hit := bad & set(p["allergens"]):
        return f"contains your allergen: {', '.join(hit)}"
    ok = {"veg": d["veg_type"] == "veg", "jain": d["veg_type"] == "veg" and d["jain_friendly"],
          "eggetarian": d["veg_type"] != "nonveg", "nonveg": True}[p["diet"]]
    return None if ok else f"breaks your {p['diet']} diet"

dish = lambda d, p: Dish(**{**d, "eta_minutes": eta(d, p)})
rest = lambda r, ds: Restaurant(**r, dishes=ds)

def search(u, query="", cuisine="", veg_only=False, max_price=None, min_rating=0.0, max_eta=None):
    _, p = u
    found = {}
    for d in D.values():
        r = R[d["restaurant_id"]]
        if (r["city"].lower() != p["city"] or not r["is_open"] or unsafe(d, p)
                or r["rating"] < min_rating or cuisine.lower() not in r["cuisine"].lower()
                or query.lower() not in (d["name"] + " " + r["name"]).lower() or (veg_only and d["veg_type"] != "veg")
                or (max_price is not None and d["price"] > max_price)
                or (max_eta is not None and eta(d, p) > max_eta)):
            continue
        found.setdefault(r["id"], []).append(d)
    top = sorted(found, key=lambda i: -R[i]["rating"])[:10]
    return [rest(R[i], [dish(d, p) for d in sorted(found[i], key=lambda d: -d["rating"])[:3]]) for i in top]

def menu(u, rid):
    if rid not in R: raise ValueError("unknown restaurant")
    return rest(R[rid], [dish(d, u[1]) for d in D.values() if d["restaurant_id"] == rid and not unsafe(d, u[1])])

def check(d, p):
    r = R[d["restaurant_id"]]
    if not r["is_open"]: raise ValueError("restaurant is closed")
    if r["city"].lower() != p["city"]: raise ValueError("restaurant does not deliver to your city")
    if why := unsafe(d, p): raise ValueError(f"blocked: {d['name']} {why}")

def view(u) -> Cart:
    rows = db.execute("SELECT dish_id,qty FROM cart WHERE user_id=? ORDER BY dish_id", (u[0],)).fetchall()
    items = [Line(dish_id=i, name=D[i]["name"], qty=q, price=D[i]["price"]) for i, q in rows]
    return Cart(restaurant_id=D[rows[0][0]]["restaurant_id"] if rows else None, items=items,
                total=sum(l.qty * l.price for l in items))

def add(u, dish_id, qty):
    if qty <= 0:
        db.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?", (u[0], dish_id))
        return view(u)
    if dish_id not in D: raise ValueError("unknown dish")
    if qty > 50: raise ValueError("maximum quantity is 50")
    check(D[dish_id], u[1])
    if view(u).restaurant_id not in (None, D[dish_id]["restaurant_id"]):
        raise ValueError("cart has another restaurant; remove those items (quantity 0) first")
    db.execute("INSERT OR REPLACE INTO cart VALUES(?,?,?)", (u[0], dish_id, qty))  # sets qty
    return view(u)

def checked_cart(u):
    c = view(u)
    if not c.items: raise ValueError("cart is empty")
    for l in c.items: check(D[l.dish_id], u[1])
    return c

def preview(u, max_total=None):
    c = checked_cart(u)
    if max_total is not None and c.total > max_total:
        raise ValueError(f"total {c.total} exceeds the limit of {max_total}")
    cid = secrets.token_urlsafe(12)
    db.execute("INSERT INTO conf(id,user_id,hash,expires) VALUES(?,?,?,?)",
               (cid, u[0], sha(c.model_dump_json()), time.time() + TTL))
    return Preview(**c.model_dump(), confirmation_id=cid, expires_in_seconds=TTL,
                   over_profile_budget=c.total > u[1]["budget"], needs_high_value_confirmation=c.total > LIMIT)

def place(u, cid, confirm_high_value=False):
    c = checked_cart(u)
    row = db.execute("SELECT hash FROM conf WHERE id=? AND user_id=? AND used=0 AND expires>?",
                     (cid, u[0], time.time())).fetchone()
    if not row or row[0] != sha(c.model_dump_json()):
        raise ValueError("invalid or expired confirmation id, or cart changed; call preview_order again")
    if c.total > LIMIT and not confirm_high_value:
        raise ValueError(f"total {c.total} is above {LIMIT}: ask the user again, then set confirm_high_value")
    db.execute("UPDATE conf SET used=1 WHERE id=?", (cid,))
    oid = "O" + secrets.token_hex(6)
    db.execute("INSERT INTO orders(id,user_id,items,total,created) VALUES(?,?,?,?,?)",
               (oid, u[0], json.dumps([l.model_dump() for l in c.items]), c.total, time.time()))
    db.execute("DELETE FROM cart WHERE user_id=?", (u[0],))
    return track(u, oid)

def track(u, oid):
    row = db.execute("SELECT items,total,created,cancelled FROM orders WHERE id=? AND user_id=?",
                     (oid, u[0])).fetchone()
    if not row: raise ValueError("order not found")
    status = "CANCELLED" if row[3] else STATES[min(int((time.time() - row[2]) / STEP), 4)]
    return Order(order_id=oid, status=status, total=row[1], items=json.loads(row[0]))

def cancel(u, oid):
    if track(u, oid).status not in STATES[:2]: raise ValueError("too late to cancel")
    db.execute("UPDATE orders SET cancelled=1 WHERE id=?", (oid,))
    return track(u, oid)
