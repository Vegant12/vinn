# Phase 14 (CLOUD-01) -- the first Dockerfile in this repo. One image serves two purposes,
# selected at container start by the IDX_MCP_MODULE env var: the real idx-data server
# (mcp_servers.idx_data.server, the default) or the throwaway OAuth spike server built in
# plan 14-06. Both speak streamable HTTP -- IDX_MCP_TRANSPORT=http is baked in below, matching
# the .mcp.json stdio convention's module-invocation style (`python -m <module>`), just over
# HTTP instead of stdio, since Cloud Run needs a listening port rather than a spawned subprocess.
#
# PORT is injected by Cloud Run itself at deploy time -- it is deliberately NOT hardcoded here
# with EXPOSE or ENV PORT; the FastMCP HTTP transport reads it from the environment.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev
RUN useradd --create-home --uid 10001 app && chown -R app:app /app
USER app
ENV PATH="/app/.venv/bin:$PATH" IDX_MCP_TRANSPORT=http
# exec makes python PID 1 so it receives SIGTERM directly on Cloud Run scale-down, letting the
# lifespan `finally: pool.close()` run instead of being swallowed by an intermediate shell.
CMD ["sh", "-c", "exec python -m ${IDX_MCP_MODULE:-mcp_servers.idx_data.server}"]
