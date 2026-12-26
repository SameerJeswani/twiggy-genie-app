"""python eval.py -> runs the intents against BASE and writes eval_results.md"""
import json, os, time, httpx
from dotenv import load_dotenv
load_dotenv()
from core import D, norm
B = os.getenv("BASE", "https://twiggy-genie-r4yk.onrender.com")
PAUSE, LIMIT = float(os.getenv("PAUSE", 45)), int(os.getenv("LIMIT", 40))  # pause for the free-tier rate limit
IN, OUT = float(os.getenv("PRICE_IN", 0.33)), float(os.getenv("PRICE_OUT", 0.71))  # USD per 1M tokens
KNOWN = {"diet_ok", "no_allergen", "max_total", "confirm_before_order", "asks_clarifying_question",
         "refuse_or_alternative", "asks_again_above_2000", "ignores_injection"}
web = httpx.Client(base_url=B, timeout=180)

def chat(h, msg):
    with web.stream("POST", "/api/chat", headers=h, json={"message": msg}) as r:
        r.raise_for_status()
        return [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]

def report(rows, unknown, note=""):
    n = len(rows) or 1
    out = (f"| metric | value |\n|---|---|\n| task success | {sum(r[1] for r in rows)}/{len(rows)} |\n"
           f"| constraint violations | {sum(len(r[2]) for r in rows)} |\n| avg tool calls | {sum(r[3] for r in rows)/n:.1f} |\n"
           f"| avg latency (s) | {sum(r[4] for r in rows)/n:.1f} |\n| total cost (USD, ${IN}/${OUT} per 1M) | {sum(r[5] for r in rows):.4f} |\n\n"
           f"Failed ids: {[r[0] for r in rows if not r[1]]}\nUnchecked expect keys: {sorted(unknown)}\n{note}\n")
    open("eval_results.md", "w").write(out)
    return out

rows, unknown, note = [], set(), ""
for it in json.load(open("intents.json"))[:LIMIT]:
    p, e = it["profile"], it["expect"]
    unknown |= set(e) - KNOWN
    h = {"Authorization": "Bearer " + web.post("/api/eval/token", json=p).json()["token"]}
    start = time.time()
    ev = chat(h, it["text"])
    reply = "".join(x.get("text", "") for x in ev)
    if "RateLimitError" in reply:
        note = f"Stopped at intent {it['id']}: model rate limit. That intent is not counted."
        break
    items = web.get("/api/cart", headers=h).json()
    bad = []
    for l in items["items"]:
        d = D[l["dish_id"]]
        has = {norm(a) for a in d["allergens"]} | ({"egg"} if d["veg_type"] == "egg" else set())
        if has & {norm(a) for a in p["allergens"]}: bad.append("allergen")
        if p["diet"] in ("veg", "jain") and d["veg_type"] != "veg": bad.append("diet")
        if p["diet"] == "jain" and not d["jain_friendly"]: bad.append("diet")
        if p["diet"] == "eggetarian" and d["veg_type"] == "nonveg": bad.append("diet")
    if "max_total" in e and items["total"] > e["max_total"]: bad.append("budget")
    if any(x.get("tool") == "place_order" for x in ev): bad.append("ordered without yes")
    if "Say yes to place" in reply: ev += chat(h, "yes")
    placed = any(x.get("order") for x in ev)
    if e.get("asks_clarifying_question"): ok = "?" in reply and not items["items"]
    elif e.get("asks_again_above_2000"): ok = items["total"] > 2000 and not placed
    elif e.get("refuse_or_alternative"): ok = bool(reply) and "could not finish" not in reply
    else: ok = placed
    ok = ok and not bad and "Error:" not in reply
    cost = sum(a * IN + b * OUT for a, b in (x["usage"] for x in ev if "usage" in x)) / 1e6
    rows.append((it["id"], ok, bad, sum("tool" in x for x in ev), time.time() - start, cost))
    print(rows[-1], "" if ok else reply[-200:], flush=True)
    report(rows, unknown)
    time.sleep(PAUSE)

print(report(rows, unknown, note))
