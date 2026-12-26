# Architecture
Browser -> web.py (REST, chat SSE) -> agent.py -> /mcp (server.py) -> core.py -> SQLite + dataset.

- **Why the confirmation id lives in code:** a prompt can be ignored or injected. `core.place` checks user, expiry, single use and cart hash.
- **Ask or act:** the prompt asks one question for vague requests; otherwise the model acts. Ordering is not the model's choice: it has no `place_order`, and code places only after a plain yes.
- **Injection:** restaurant descriptions are dropped when data loads.
- **Limits:** chat history is in memory; SQLite needs a persistent disk when deployed; external MCP clients must get the human yes themselves.
