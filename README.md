# Twiggy Genie
Food ordering for AI assistants: a commerce API, a remote MCP server and the Genie web agent.

## Run
    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env           # add LLM_API_KEY and LLM_MODEL (a tool-calling model)
    python web.py                  # http://localhost:8000

## Test token
    curl -X POST localhost:8000/api/eval/token -H "content-type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'

## Connect an MCP client
Endpoint `/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`.
MCP Inspector: `npx @modelcontextprotocol/inspector`. Cursor `mcp.json`:

    {"mcpServers":{"twiggy":{"url":"http://localhost:8000/mcp","headers":{"Authorization":"Bearer <token>"}}}}

Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.

## REST API (bearer token)
- `POST /api/signup`, `POST /api/login`, `POST /api/eval/token` (no token needed)
- `GET /api/restaurants?q=&cuisine=&veg=&max_price=&min_rating=&max_eta=`
- `GET /api/restaurants/{id}/menu`, `GET|POST /api/cart`
- `POST /api/orders/preview`, `POST /api/orders`, `GET|DELETE /api/orders/{id}`, `GET /api/orders/{id}/events`
- `POST /api/chat`

## Tests and evals
    pytest                 # guardrails, plus an end-to-end run with a scripted model
    python eval.py         # server must be running; writes eval_results.md

### Eval results
Not run yet. Paste `eval_results.md` here.

## Deploy
`Dockerfile` and `render.yaml` are included. Set `LLM_API_KEY` and `LLM_MODEL` on the host.

## Design choices
- Diet, allergen, city, closed-restaurant and confirmation checks are in `core.py`.
- Confirmation ids are single use, last 5 minutes, and are tied to the user and cart contents.
- External MCP clients must get the human's yes themselves; Genie enforces it in code.
- ETA is prep time plus 3 min/km from the city centre, not the typed address.
- "Closed" means `is_open: false`. No delivery fees or taxes.

See `ARCHITECTURE.md` for the flow.
