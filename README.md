# Twiggy Genie

Food ordering for AI assistants: a commerce API, a remote MCP server and the Genie web agent.

- **Live app:** https://twiggy-genie-r4yk.onrender.com
- **MCP endpoint:** https://twiggy-genie-r4yk.onrender.com/mcp (Streamable HTTP)

The app runs on a free Render instance, so the first request after idle time can take about a minute.

## Demo login

Press **Try demo**, or use `demo@genie.test` / `demo12345` (veg, Bengaluru). Signing in elsewhere ends the earlier session.

## Get a test token

```bash
curl -X POST https://twiggy-genie-r4yk.onrender.com/api/eval/token \
  -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

`diet` is `veg`, `jain`, `eggetarian` or `nonveg`. Cities: Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune.

## Connect an MCP client

Send the header `Authorization: Bearer <token>`.

- **MCP Inspector:** run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP and enter the endpoint and header.
- **Cursor** (`mcp.json`):

```json
{"mcpServers":{"twiggy":{"url":"https://twiggy-genie-r4yk.onrender.com/mcp","headers":{"Authorization":"Bearer <token>"}}}}
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

## Features

- Sign up and log in, with address, diet, allergens and budget.
- Diet and allergen checks in code.
- `place_order` needs a valid confirmation id from `preview_order`.
- Genie streams replies, shows each tool call and keeps a live cart.
- Orders move from PLACED to DELIVERED through a simulator, shown in chat.
- Voice input and spoken replies (browser support varies), Hinglish, and past-order memory.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env           # set LLM_API_KEY and LLM_MODEL
python web.py                  # http://localhost:8000
```

The live app uses `openai/gpt-oss-120b` on Groq and switches to `openai/gpt-oss-20b` when the free limit is hit (set `LLM_FALLBACK` to change it).

## Deploy

On Render choose New → Blueprint, select this repo (it uses `render.yaml`), then set `LLM_API_KEY` and `LLM_MODEL`.

## REST API

- `POST /api/signup`, `POST /api/login`, `POST /api/eval/token`
- `GET /api/restaurants?q=&cuisine=&veg=&max_price=&min_rating=&max_eta=`
- `GET /api/restaurants/{id}/menu`, `GET|POST /api/cart`
- `POST /api/orders/preview`, `POST /api/orders`, `GET|DELETE /api/orders/{id}`
- `GET /api/orders/{id}/events`, `POST /api/chat`

All except sign up, log in and the test token need the bearer token.

## Tests and evals

```bash
pytest           # guardrails, plus an end-to-end order with a scripted model
python eval.py   # runs the sample intents against the live app; writes eval_results.md
```

Set `BASE` to test another server, `LIMIT` for the number of intents and `PAUSE` for the seconds between them.

## Eval results

Run on 2026-12-26 with GitHub Actions against the live app.

This run was before the prompt change described in Eval history.

| metric | value |
|---|---|
| task success | 17/40 |
| constraint violations | 0 |
| avg tool calls | 1.3 |
| avg latency (s) | 1.4 |
| total cost (USD, $0.33/$0.71 per 1M) | 0.0677 |

Failed ids: [1, 2, 5, 6, 7, 8, 9, 13, 14, 15, 16, 20, 21, 22, 23, 27, 28, 29, 30, 34, 35, 36, 37]
Unchecked expect keys: []

A task passes if it has no violation and the order is placed after "yes". Clarify, refuse and over-₹2000 intents pass on that behaviour instead.

## Eval history

First run: 17/40, 0 violations (23 intents did not reach the expected outcome). In a live test Genie listed options and asked which one instead of building a cart, so the prompt now tells it to pick the best match. The order still needs a "yes".

## Feature status

| Feature | Status |
|---|---|
| Auth and profile, commerce API, guardrails | Done |
| MCP server | Done; tested with the Python MCP client |
| Genie, streaming, tool trace, live tracking | Done |
| Evals | Done |
| Past-order memory, voice, Hinglish | Built, not tested |
| Group orders | Not built |

## Code layout

| File | Purpose |
|---|---|
| `core.py` | Commerce rules and guardrails |
| `server.py` | MCP tools, bearer auth, test token |
| `agent.py` | Genie agent (an MCP client) |
| `web.py` | REST API, chat stream, entry point |
| `index.html` | Web app |
| `*.json` | Dataset |

See [ARCHITECTURE.md](ARCHITECTURE.md) for design decisions.

## Known limitations

- Delivery time is estimated from the city centre, not the user's address.
- Accounts and orders are lost when the free instance restarts.
- The saved profile budget only warns. A limit given in the request (`max_total`) blocks the preview.
- External MCP clients must get the user's "yes" themselves. Genie enforces it in code.
- "Closed" means `is_open: false`; opening hours are not checked. No delivery fees or taxes.

## AI usage log

- Claude (Anthropic) wrote most of the code, tests, eval script, workflow and documentation.
- I created the repository, uploaded the files, set up Render and Groq, ran the eval and tested the live app.
- Genie itself uses `openai/gpt-oss-120b` on Groq.
