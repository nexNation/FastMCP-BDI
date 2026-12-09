# GitHub Copilot Instructions for FastMCP-BDI

Follow the complete AI engineering and documentation guide in [`AGENTS.md`](../AGENTS.md).

Key reminders:
- Extend `FastMCPBDI` (from `fastmcp_bdi.peer`) or `BDIRouter` (from `fastmcp_bdi.router`) — never fork FastMCP internals or build ad-hoc webhook routes.
- Mark reverse callback targets with `@peer.callback_tool`.
- Test multi-node Streamable HTTP flows in-memory with `VirtualBDIMesh` (`fastmcp_bdi.testing`).
- Maintain 4-language documentation parity (`EN`, `PT`, `ES`, `DE`) across `README*.md` and `docs/{en,pt,es,de}/`, and verify with `uv run mkdocs build --strict` and `uv run pytest -v`.
