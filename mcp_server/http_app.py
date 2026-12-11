"""One web service for the pilot (Cloud Run):

  /<MCP_PATH_SECRET>/mcp   Claude's custom connector (MCP over streamable HTTP)
  /inbox/?token=...        the owner's approval inbox and files (OWNER_TOKEN)
  /healthz                 health check

Claude only knows the MCP address. The approval inbox needs OWNER_TOKEN, which Claude never sees.

    MCP_PATH_SECRET=... OWNER_TOKEN=... uvicorn mcp_server.http_app:app --port 8080
"""
import contextlib
import os

from a2wsgi import WSGIMiddleware
from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route

from approval_inbox.app import app as inbox_app
from copilot.config import SETTINGS
from mcp_server.server import server, store

SECRET = os.environ.get("MCP_PATH_SECRET", "")
if len(SECRET) < 24:
    raise SystemExit("Set MCP_PATH_SECRET to a random string of 24+ characters (e.g. `openssl rand -hex 24`).")
if len(os.environ.get("OWNER_TOKEN", "")) < 16:
    raise SystemExit("Set OWNER_TOKEN to a random string of 16+ characters.")

try:  # MCP SDK v2
    from mcp.server.transport_security import TransportSecuritySettings
    mcp_app = server.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, host="0.0.0.0",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
except TypeError:  # v1
    server.settings.streamable_http_path = "/mcp"
    server.settings.stateless_http = True
    mcp_app = server.streamable_http_app()


@contextlib.asynccontextmanager
async def lifespan(_app):
    if SETTINGS.get("adapter_mode") == "live" and os.environ.get("HUBSPOT_TOKEN"):
        try:
            from copilot.live import hubspot
            print("HubSpot sync:", hubspot.sync_into(store()))
        except Exception as e:  # keep serving; the tool can retry
            print("HubSpot sync failed at startup:", e)
    async with mcp_app.router.lifespan_context(mcp_app):
        yield


async def healthz(_request):
    return JSONResponse({"ok": True, "mode": SETTINGS.get("adapter_mode")})


async def not_found(_request):
    return PlainTextResponse("not found", status_code=404)


app = Starlette(lifespan=lifespan, routes=[
    Route("/healthz", healthz),
    Mount(f"/{SECRET}", app=mcp_app),
    Mount("/inbox", app=WSGIMiddleware(inbox_app)),
    Route("/", not_found),
])
