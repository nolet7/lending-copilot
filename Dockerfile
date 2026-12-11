# Remote MCP server (custom connector) e.g. on Google Cloud Run. Put behind auth (see docs/SETUP_IN_CLAUDE.md).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV COPILOT_STATE=/data/state COPILOT_OUT=/data/out PORT=8080
CMD ["sh", "-c", "python -m mcp_server.server --http --port ${PORT}"]
