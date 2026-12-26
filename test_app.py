"""End to end with a scripted model: auth, MCP, agent, confirmation gate."""
import json, os, threading, time
os.environ.update(DB=":memory:", PORT="8765", LLM_API_KEY="x", LLM_MODEL="fake", NO_PROXY="127.0.0.1")
from types import SimpleNamespace as N
import httpx, openai, uvicorn
import agent, core, web

DISH = next(d for d in core.D.values() if d["veg_type"] == "veg" and not d["allergens"]
            and core.R[d["restaurant_id"]]["city"] == "Bengaluru" and core.R[d["restaurant_id"]]["is_open"])

class FakeLLM:
    def __init__(self, **_): self.chat = N(completions=self)
    async def create(self, messages, model, **_):
        if model == "fake":  # the main model is always rate limited here
            raise openai.RateLimitError("limit", body=None, response=httpx.Response(429, request=httpx.Request("POST", "http://x")))
        name, args = ("preview_order", {}) if messages[-1]["role"] == "tool" else ("add_to_cart", {"dish_id": DISH["id"]})
        async def gen():
            call = N(index=0, id=name, function=N(name=name, arguments=json.dumps(args)))
            yield N(usage=None, choices=[N(delta=N(content=None, tool_calls=[call]))])
        return gen()

def test_orders_only_after_yes(monkeypatch):
    monkeypatch.setattr(agent, "AsyncOpenAI", FakeLLM)
    srv = uvicorn.Server(uvicorn.Config(web.app, port=8765, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started: time.sleep(0.05)
    B = "http://127.0.0.1:8765"
    body = {"email": "a@b.co", "password": "password1", "profile": {"diet": "veg", "city": "Bengaluru"}}
    assert "token" in httpx.post(B + "/api/signup", json=body).json()
    h = {"Authorization": "Bearer " + httpx.post(B + "/api/login", json=body).json()["token"]}
    say = lambda m: httpx.post(B + "/api/chat", headers=h, json={"message": m}, timeout=30).text
    first = say("dosa please")
    assert "Say yes" in first and '"order"' not in first, first
    second = say("yes")
    assert '"order"' in second, second
    assert httpx.get(B + "/api/cart", headers=h).json()["items"] == []
    assert httpx.post(B + "/mcp").status_code == 401
    assert httpx.get(B + "/").status_code == 200
    assert "token" in httpx.post(B + "/api/login", json={"email": "demo@genie.test", "password": "demo12345"}).json()
    monkeypatch.setenv("LLM_FALLBACK", "fake")
    assert "limit is used up" in say("dosa please")
    srv.should_exit = True
