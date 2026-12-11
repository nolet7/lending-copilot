#!/bin/sh
set -e
mkdir -p "$COPILOT_STATE" "$COPILOT_OUT"
CMD="uvicorn mcp_server.http_app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips=*"
if [ -n "$LITESTREAM_BUCKET" ]; then
  litestream restore -if-replica-exists -config /etc/litestream.yml "$COPILOT_STATE/copilot.db"
  exec litestream replicate -config /etc/litestream.yml -exec "$CMD"
fi
exec $CMD
