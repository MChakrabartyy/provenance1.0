# The whole of Unsum in one container: the website, the API at /api and the MCP server at /mcp.
FROM node:22-alpine AS site
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 UNSUM_SITE=/site PORT=8000
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir --root-user-action=ignore uv && uv sync --locked --no-dev && pip uninstall -y uv
COPY backend/unsum ./unsum
COPY --from=site /site/dist /site
RUN useradd --system unsum
USER unsum
EXPOSE 8000
CMD ["sh", "-c", "exec .venv/bin/uvicorn unsum.main:app --host 0.0.0.0 --port $PORT"]
