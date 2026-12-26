"""Run this: MCP server, REST Commerce API and Genie in one process."""
import asyncio, hashlib, hmac, os, secrets, uvicorn
from starlette.responses import FileResponse, JSONResponse, StreamingResponse
from dotenv import load_dotenv
load_dotenv()
import agent, core, server, json

app = server.app
core.db.execute("CREATE TABLE IF NOT EXISTS accounts(email TEXT PRIMARY KEY, salt BLOB, pw BLOB, user_id INT)")
hpw = lambda p, salt: hashlib.scrypt(p.encode(), salt=salt, n=2**14, r=8, p=1)

def route(path, method="GET", auth=True):
    def deco(fn):
        async def handler(req):
            u = server.bearer(req) if auth else None
            if auth and not u: return JSONResponse({"error": "unauthorized"}, 401)
            try:
                body = await req.json() if await req.body() else {}
                out = fn(req, u, body)
                if isinstance(out, StreamingResponse): return out
                if isinstance(out, list): out = [x.model_dump() for x in out]
                return JSONResponse(out.model_dump() if hasattr(out, "model_dump") else out)
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                return JSONResponse({"error": str(e)}, 400)
        app.add_route(path, handler, methods=[method])
        return fn
    return deco

@route("/api/signup", "POST", False)
def signup(req, u, b):
    email = b["email"].strip().lower()
    if "@" not in email or len(b["password"]) < 8: raise ValueError("need an email and a password of 8+ characters")
    if core.db.execute("SELECT 1 FROM accounts WHERE email=?", (email,)).fetchone(): raise ValueError("email already used")
    token, salt = core.create_user(b["profile"]), secrets.token_bytes(16)
    p = b["profile"]
    uid = core.user(token)[0]
    prof = {**core.user(token)[1], "address": p.get("address", "")}
    core.db.execute("UPDATE users SET profile=? WHERE id=?", (json.dumps(prof), uid))
    core.db.execute("INSERT INTO accounts VALUES(?,?,?,?)", (email, salt, hpw(b["password"], salt), uid))
    return {"token": token}

# Shared demo login, re-created on each start because the free host wipes the database.
try:
    signup(None, None, {"email": "demo@genie.test", "password": "demo12345",
                        "profile": {"diet": "veg", "city": "Bengaluru", "address": "Indiranagar"}})
except ValueError:
    pass

@route("/api/login", "POST", False)
def login(req, u, b):
    row = core.db.execute("SELECT salt,pw,user_id FROM accounts WHERE email=?", (b["email"].strip().lower(),)).fetchone()
    if not row or not hmac.compare_digest(row[1], hpw(b["password"], row[0])): raise ValueError("wrong email or password")
    token = secrets.token_urlsafe(32)
    core.db.execute("UPDATE users SET token=? WHERE id=?", (core.sha(token), row[2]))
    return {"token": token}

@route("/api/restaurants")
def restaurants(req, u, b):
    q = req.query_params
    num = lambda k, t: t(q[k]) if k in q else None
    return core.search(u, q.get("q", ""), q.get("cuisine", ""), q.get("veg") == "true",
                       num("max_price", int), num("min_rating", float) or 0, num("max_eta", int))

route("/api/restaurants/{id}/menu")(lambda req, u, b: core.menu(u, req.path_params["id"]))
route("/api/cart")(lambda req, u, b: core.view(u))
route("/api/cart", "POST")(lambda req, u, b: core.add(u, b["dish_id"], int(b.get("quantity", 1))))
route("/api/orders/preview", "POST")(lambda req, u, b: core.preview(u, b.get("max_total")))
route("/api/orders", "POST")(lambda req, u, b: core.place(u, b["confirmation_id"], b.get("confirm_high_value") is True))
route("/api/orders/{id}")(lambda req, u, b: core.track(u, req.path_params["id"]))
route("/api/orders/{id}", "DELETE")(lambda req, u, b: core.cancel(u, req.path_params["id"]))

@route("/api/orders/{id}/events")
def events(req, u, b):
    oid = req.path_params["id"]
    core.track(u, oid)
    async def gen():
        last = None
        while last not in ("DELIVERED", "CANCELLED"):
            now = core.track(u, oid).status
            if now != last: yield agent.sse(text=f"Order {oid}: {now}")
            last = now
            await asyncio.sleep(3)
    return StreamingResponse(gen(), media_type="text/event-stream")

@route("/api/chat", "POST")
def chat(req, u, b):
    token = req.headers["authorization"].removeprefix("Bearer ")
    return StreamingResponse(agent.run(token, str(b["message"])), media_type="text/event-stream")

app.add_route("/", lambda req: FileResponse(os.path.join(os.path.dirname(__file__), "index.html")))
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
