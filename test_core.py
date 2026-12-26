import os; os.environ["DB"] = ":memory:"
import pytest, core
mk = lambda **p: core.user(core.create_user({"diet": "nonveg", "city": "Bengaluru", **p}))
def pick(f=lambda d: True):
    return next(d for d in core.D.values() if f(d) and core.R[d["restaurant_id"]]["is_open"]
                and core.R[d["restaurant_id"]]["city"] == "Bengaluru")

def test_allergen_blocked():
    with pytest.raises(ValueError, match="allergen"):
        core.add(mk(allergens=["dairy"]), pick(lambda d: "dairy" in d["allergens"])["id"], 1)

def test_confirmation_rules():
    u = mk(); d = pick(); core.add(u, d["id"], 1)
    with pytest.raises(ValueError): core.place(u, "made-up")
    cid = core.preview(u).confirmation_id
    core.add(u, d["id"], 2)
    with pytest.raises(ValueError): core.place(u, cid)

def test_high_value_and_closed(monkeypatch):
    u = mk(); d = pick(); core.add(u, d["id"], 50)
    cid = core.preview(u).confirmation_id
    with pytest.raises(ValueError, match="above"): core.place(u, cid)
    monkeypatch.setitem(core.R[d["restaurant_id"]], "is_open", False)
    with pytest.raises(ValueError, match="closed"): core.place(u, cid, True)
