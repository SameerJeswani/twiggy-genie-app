# Architecture

```mermaid
flowchart LR
  B[Browser] -->|REST, chat SSE| W[web.py]
  W --> A[agent.py: Genie]
  A -->|tool calls| L[LLM on Groq]
  A -->|MCP, user token| M["/mcp : server.py"]
  X[External MCP clients] --> M
  W --> C[core.py: rules]
  M --> C
  C --> D[(SQLite)]
  C --> J[JSON catalogue in memory]
```

## Data model
| Table | Columns |
|---|---|
| users | id, token (SHA-256), profile (diet, allergens, city, location, budget) |
| accounts | email, salt, pw (scrypt), user_id |
| cart | user_id, dish_id, qty |
| conf | id, user_id, cart hash, expires, used |
| orders | id, user_id, items, total, created, cancelled |

Restaurants and dishes are read from JSON at start. Descriptions are dropped, so injected text never reaches a model.

## Order flow
`add_to_cart` → `preview_order` (issues a confirmation id) → the user says yes → `place_order`.

- **Why the id lives in code:** a prompt can be ignored or injected. The server checks owner, expiry, single use and that the cart is unchanged.
- **Ask or act:** Genie asks one question only when it cannot tell what to order. Its model has no `place_order` tool; code places the order after a plain yes.

## Trade-offs
- SQLite is simple but is wiped when the free host restarts.
- Order status is computed from elapsed time, so no background worker is needed.
- Genie calls its own `/mcp` endpoint: one extra hop, but the same path as outside clients.
- Outside MCP clients cannot be forced to ask a human.
- Chat history is in memory and is lost on restart.
