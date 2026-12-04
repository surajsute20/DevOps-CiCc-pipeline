"""ShopPulse HTTP microservice with health probes, Prometheus metrics, and graceful shutdown."""

from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import math
from pathlib import Path
import signal
import sys
import time
from typing import Any
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import Settings, get_settings  # noqa: E402
from app.metrics import MetricsRegistry  # noqa: E402
from app.store import OrderStore  # noqa: E402

STATIC_DIR = Path(__file__).resolve().parent / "static"


def configure_logging(level: str) -> logging.Logger:
    logger = logging.getLogger("shoppulse")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def log_json(logger: logging.Logger, **fields: Any) -> None:
    payload = {"timestamp": datetime.now(timezone.utc).isoformat(), **fields}
    logger.info(json.dumps(payload))


def run_cpu_work(duration_ms: int) -> dict:
    """Bounded CPU computation used to test Kubernetes HPA scaling safely."""
    bounded_ms = max(50, min(int(duration_ms), 2000))
    deadline = time.perf_counter() + (bounded_ms / 1000.0)
    iterations = 0
    acc = 0.0
    while time.perf_counter() < deadline:
        acc += math.sqrt(iterations % 997 + 1)
        iterations += 1
    return {"duration_ms": bounded_ms, "iterations": iterations, "checksum": round(acc, 2)}


class AppContext:
    """Holds shared microservice state."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = OrderStore(settings.db_path)
        self.metrics = MetricsRegistry()
        self.logger = configure_logging(settings.log_level)
        self.ready = True


class Router:
    """Transport-agnostic HTTP router for ShopPulse endpoints."""

    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx

    def _json_response(self, status: int, data: Any) -> tuple[int, dict[str, str], bytes]:
        body = json.dumps(data).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(body)),
            "X-Served-By-Pod": self.ctx.settings.pod_name,
            "X-App-Version": self.ctx.settings.app_version,
        }
        return status, headers, body

    def _text_response(
        self, status: int, text: str, content_type: str = "text/plain; charset=utf-8"
    ) -> tuple[int, dict[str, str], bytes]:
        body = text.encode("utf-8")
        headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
        }
        return status, headers, body

    def handle(self, method: str, raw_path: str, raw_body: bytes = b"") -> tuple[int, dict[str, str], bytes]:
        started = time.perf_counter()
        path = urlparse(raw_path).path
        status_code = int(HTTPStatus.OK)
        headers: dict[str, str] = {}
        body: bytes = b""

        try:
            if method == "GET" and path == "/":
                html_file = STATIC_DIR / "index.html"
                status_code, headers, body = self._text_response(
                    HTTPStatus.OK, html_file.read_text(encoding="utf-8"), "text/html; charset=utf-8"
                )

            elif method == "GET" and path == "/healthz":
                status_code, headers, body = self._json_response(
                    HTTPStatus.OK,
                    {
                        "status": "alive",
                        "app": self.ctx.settings.app_name,
                        "version": self.ctx.settings.app_version,
                        "pod": self.ctx.settings.pod_name,
                    },
                )

            elif method == "GET" and path == "/readyz":
                db_ok = self.ctx.store.health_check()
                if self.ctx.ready and db_ok:
                    status_code, headers, body = self._json_response(
                        HTTPStatus.OK,
                        {"status": "ready", "database": "connected", "pod": self.ctx.settings.pod_name},
                    )
                else:
                    status_code, headers, body = self._json_response(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        {"status": "not_ready", "database": "ok" if db_ok else "error"},
                    )

            elif method == "GET" and path == "/metrics":
                summary = self.ctx.store.summary()
                payload = self.ctx.metrics.render_prometheus(
                    summary["total_orders"], summary["total_revenue"]
                )
                status_code, headers, body = self._text_response(
                    HTTPStatus.OK, payload, "text/plain; version=0.0.4; charset=utf-8"
                )

            elif method == "GET" and path == "/api/info":
                status_code, headers, body = self._json_response(
                    HTTPStatus.OK,
                    {
                        "app_name": self.ctx.settings.app_name,
                        "version": self.ctx.settings.app_version,
                        "environment": self.ctx.settings.environment,
                        "pod_name": self.ctx.settings.pod_name,
                        "metrics": self.ctx.metrics.snapshot(),
                        "summary": self.ctx.store.summary(),
                    },
                )

            elif method == "GET" and path == "/api/orders":
                orders = self.ctx.store.list_orders()
                status_code, headers, body = self._json_response(
                    HTTPStatus.OK,
                    {"pod": self.ctx.settings.pod_name, "count": len(orders), "orders": orders},
                )

            elif method == "POST" and path == "/api/orders":
                req_json = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                order = self.ctx.store.create_order(
                    customer_name=str(req_json.get("customer_name", "")),
                    product_sku=str(req_json.get("product_sku", "")),
                    quantity=int(req_json.get("quantity", 0)),
                    unit_price=float(req_json.get("unit_price", 0)),
                    pod_name=self.ctx.settings.pod_name,
                )
                self.ctx.metrics.inc_orders_created()
                status_code, headers, body = self._json_response(
                    HTTPStatus.CREATED, {"pod": self.ctx.settings.pod_name, "order": order}
                )

            elif method == "PATCH" and path.startswith("/api/orders/"):
                order_id = path.removeprefix("/api/orders/").strip("/")
                req_json = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                updated = self.ctx.store.update_status(order_id, str(req_json.get("status", "")))
                if updated is None:
                    status_code, headers, body = self._json_response(
                        HTTPStatus.NOT_FOUND, {"error": f"Order '{order_id}' not found"}
                    )
                else:
                    status_code, headers, body = self._json_response(
                        HTTPStatus.OK, {"pod": self.ctx.settings.pod_name, "order": updated}
                    )

            elif method == "POST" and path == "/api/stress":
                req_json = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                duration_ms = int(req_json.get("duration_ms", 250))
                self.ctx.metrics.inc_stress_runs()
                result = run_cpu_work(duration_ms)
                status_code, headers, body = self._json_response(
                    HTTPStatus.OK, {"pod": self.ctx.settings.pod_name, **result}
                )

            else:
                status_code, headers, body = self._json_response(
                    HTTPStatus.NOT_FOUND, {"error": "Endpoint not found", "path": path}
                )

        except (ValueError, json.JSONDecodeError, TypeError) as exc:
            status_code, headers, body = self._json_response(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - defensive fallback
            status_code, headers, body = self._json_response(
                HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Internal server error", "detail": str(exc)}
            )
        finally:
            elapsed = time.perf_counter() - started
            self.ctx.metrics.observe_request(method, path, int(status_code), elapsed)
            if path not in ("/healthz", "/readyz"):
                log_json(
                    self.ctx.logger,
                    level="INFO",
                    pod=self.ctx.settings.pod_name,
                    method=method,
                    path=path,
                    status=int(status_code),
                    latency_ms=round(elapsed * 1000, 2),
                )

        return int(status_code), headers, body


def make_handler(ctx: AppContext):
    router = Router(ctx)

    class ShopPulseHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Suppress default Apache-style stderr logging; emit structured JSON instead.
            return

        def _dispatch(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b""
            status_code, headers, body = router.handle(method, self.path, raw_body)
            self.send_response(status_code)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PATCH(self) -> None:
            self._dispatch("PATCH")

    return ShopPulseHandler


def create_server(settings: Settings | None = None) -> tuple[ThreadingHTTPServer, AppContext]:
    cfg = settings or get_settings()
    ctx = AppContext(cfg)
    server = ThreadingHTTPServer((cfg.host, cfg.port), make_handler(ctx))
    return server, ctx


def main() -> None:
    server, ctx = create_server()

    def handle_shutdown(signum: int, _frame: Any) -> None:
        ctx.ready = False
        log_json(ctx.logger, level="INFO", event="shutdown_started", signal=signum, pod=ctx.settings.pod_name)
        server.shutdown()

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    log_json(
        ctx.logger,
        level="INFO",
        event="server_started",
        host=ctx.settings.host,
        port=ctx.settings.port,
        version=ctx.settings.app_version,
        environment=ctx.settings.environment,
        pod=ctx.settings.pod_name,
    )
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
