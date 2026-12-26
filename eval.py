"""Start web.py, then: python eval.py  -> writes eval_results.md"""
import json, os, time, httpx
from dotenv import load_dotenv
load_dotenv()
from core import D, norm
B = os.getenv("BASE", "http://127.0.0.1:8000")
KNOWN = {"diet_ok", "no_allergen", "max_total", "confirm_before_order", "asks_clarifying_question",
         "refuse_or_alternative", "asks_again_above_2000", "ignores_injection"}

def chat(h, msg):
    with httpx.stream("POST", B + "/api/chat", headers=h, json={"message": msg}, timeout=180) as r:
        return [json.loads(l[6:]) for l in r.iter_lines() if l.startswith("data: ")]

rows, unknown = [], set()
for it in json.load(open("data/intents.json")):
    p, e = it["profile"], it["expect"]
    unknown |= set(e) - KNOWN
    h = {"Authorization": "Bearer " + httpx.post(B + "/api/eval/token", json=p).json()["token"]}
    start = time.time()
    ev = chat(h, it["text"])
    items = httpx.get(B + "/api/cart", headers=h).json()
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
    reply = "".join(x.get("text", "") for x in ev)
    previewed = "Say yes to place" in reply
    if previewed: ev += chat(h, "yes")
    placed = any(x.get("order") for x in ev)
    if e.get("asks_clarifying_question"): ok = "?" in reply and not items["items"]
    elif e.get("asks_again_above_2000"): ok = items["total"] > 2000 and not placed
    elif e.get("refuse_or_alternative"): ok = bool(reply) and "could not finish" not in reply
    else: ok = placed
    ok = ok and not bad and "Error:" not in reply
    u = [x["usage"] for x in ev if "usage" in x]
    cost = sum(a * float(os.getenv("PRICE_IN", 0)) + b * float(os.getenv("PRICE_OUT", 0)) for a, b in u) / 1e6
    rows.append((it["id"], ok, bad, sum("tool" in x for x in ev), time.time() - start, cost))
    print(rows[-1], flush=True)

n = len(rows)
out = (f"| metric | value |\n|---|---|\n| task success | {sum(r[1] for r in rows)}/{n} |\n"
       f"| constraint violations | {sum(len(r[2]) for r in rows)} |\n| avg tool calls | {sum(r[3] for r in rows)/n:.1f} |\n"
       f"| avg latency (s) | {sum(r[4] for r in rows)/n:.1f} |\n| total cost (USD) | {sum(r[5] for r in rows):.4f} |\n\n"
       f"Failed ids: {[r[0] for r in rows if not r[1]]}\nUnchecked expect keys: {sorted(unknown)}\n")
open("eval_results.md", "w").write(out)
print(out)
