import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app as fastapi_app  # noqa: E402


class VercelPathRestoreMiddleware:
    """Restore original request path when Vercel rewrites /(.*) -> /api/index.py?__vercel_path=$1."""

    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") in ("http", "websocket"):
            qs_raw = (scope.get("query_string") or b"").decode("latin-1")
            if "__vercel_path=" in qs_raw:
                pairs = parse_qsl(qs_raw, keep_blank_values=True)
                restored_path = None
                remaining = []
                for k, v in pairs:
                    if k == "__vercel_path" and restored_path is None:
                        restored_path = v
                    else:
                        remaining.append((k, v))
                if restored_path is not None:
                    new_path = "/" + restored_path.lstrip("/")
                    scope = dict(scope)
                    scope["path"] = new_path
                    scope["raw_path"] = new_path.encode("utf-8")
                    scope["query_string"] = urlencode(remaining, doseq=True).encode("latin-1")
        await self.asgi_app(scope, receive, send)


app = VercelPathRestoreMiddleware(fastapi_app)
