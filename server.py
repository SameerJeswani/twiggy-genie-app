import os, uvicorn
from mcp.server.fastmcp import Context, FastMCP
from starlette.responses import JSONResponse
import core

mcp = FastMCP("twiggy", host="0.0.0.0", stateless_http=True)
bearer = lambda req: core.user(req.headers.get("authorization", "").removeprefix("Bearer "))
me = lambda ctx: bearer(ctx.request_context.request)

@mcp.tool()
def search_restaurants(ctx: Context, query: str = "", cuisine: str = "", veg_only: bool = False,
        max_price: int | None = None, min_rating: float = 0, max_eta_minutes: int | None = None) -> list[core.Restaurant]:
    """Search open restaurants in the user's city; only dishes safe for their profile. query matches dish names."""
    return core.search(me(ctx), query, cuisine, veg_only, max_price, min_rating, max_eta_minutes)

@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> core.Restaurant:
    """Menu, filtered to the user's diet and allergens."""
    return core.menu(me(ctx), restaurant_id)

@mcp.tool()
def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> core.Cart:
    """Set a dish's quantity in the cart (0 removes it)."""
    return core.add(me(ctx), dish_id, quantity)

@mcp.tool()
def view_cart(ctx: Context) -> core.Cart:
    """Show the cart."""
    return core.view(me(ctx))

@mcp.tool()
def preview_order(ctx: Context, max_total: int | None = None) -> core.Preview:
    """Preview the order; pass the user's spending limit as max_total. Show it and wait for a yes."""
    return core.preview(me(ctx), max_total)

@mcp.tool()
def place_order(ctx: Context, confirmation_id: str, confirm_high_value: bool = False) -> core.Order:
    """Place the previewed order, only after the user says yes. Above 2000 rupees ask a second time."""
    return core.place(me(ctx), confirmation_id, confirm_high_value)

@mcp.tool()
def track_order(ctx: Context, order_id: str) -> core.Order:
    """Order status."""
    return core.track(me(ctx), order_id)

@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> core.Order:
    """Cancel an order that is PLACED or ACCEPTED."""
    return core.cancel(me(ctx), order_id)

async def eval_token(req):
    try:
        return JSONResponse({"token": core.create_user(await req.json())})
    except (ValueError, TypeError, AttributeError) as e:
        return JSONResponse({"error": str(e)}, 400)

class Auth:
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            from starlette.requests import Request
            if not bearer(Request(scope)):
                return await JSONResponse({"error": "unauthorized"}, 401)(scope, receive, send)
        await self.app(scope, receive, send)

app = mcp.streamable_http_app()
app.add_route("/api/eval/token", eval_token, methods=["POST"])
app.add_middleware(Auth)
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
