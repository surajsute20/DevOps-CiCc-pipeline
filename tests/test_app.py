"""Unit and router integration tests for ShopPulse."""

import json
import os
import tempfile
import unittest

from app.config import Settings
from app.server import AppContext, Router


class ShopPulseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        db_file = os.path.join(cls._tmpdir.name, "test_shoppulse.db")
        settings = Settings(
            app_name="ShopPulse",
            app_version="1.2.3-test",
            environment="test",
            host="127.0.0.1",
            port=8080,
            db_path=db_file,
            pod_name="test-pod-01",
            log_level="WARNING",
        )
        cls.ctx = AppContext(settings)
        cls.router = Router(cls.ctx)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def _call(self, method: str, path: str, payload: dict | None = None) -> tuple[int, str, dict]:
        raw_body = json.dumps(payload).encode("utf-8") if payload is not None else b""
        status, headers, body = self.router.handle(method, path, raw_body)
        return status, body.decode("utf-8"), headers

    def test_health_and_readiness_probes(self) -> None:
        status, body, _ = self._call("GET", "/healthz")
        self.assertEqual(status, 200)
        payload = json.loads(body)
        self.assertEqual(payload["status"], "alive")
        self.assertEqual(payload["pod"], "test-pod-01")

        status, body, _ = self._call("GET", "/readyz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["database"], "connected")

    def test_readiness_fails_when_marked_not_ready(self) -> None:
        self.ctx.ready = False
        try:
            status, body, _ = self._call("GET", "/readyz")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(body)["status"], "not_ready")
        finally:
            self.ctx.ready = True

    def test_dashboard_html_served(self) -> None:
        status, body, headers = self._call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("ShopPulse Order", body)

    def test_order_lifecycle(self) -> None:
        status, body, _ = self._call("GET", "/api/orders")
        self.assertEqual(status, 200)
        initial_count = json.loads(body)["count"]
        self.assertGreaterEqual(initial_count, 3)

        status, body, headers = self._call(
            "POST",
            "/api/orders",
            {
                "customer_name": "Vikram Rao",
                "product_sku": "HELM-CHART-01",
                "quantity": 3,
                "unit_price": 45.0,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(headers.get("X-Served-By-Pod"), "test-pod-01")
        created = json.loads(body)["order"]
        self.assertEqual(created["total_amount"], 135.0)
        self.assertEqual(created["status"], "PROCESSING")

        status, body, _ = self._call("PATCH", f"/api/orders/{created['id']}", {"status": "SHIPPED"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["order"]["status"], "SHIPPED")

    def test_validation_and_not_found(self) -> None:
        status, _, _ = self._call(
            "POST",
            "/api/orders",
            {"customer_name": "", "product_sku": "BAD", "quantity": 0, "unit_price": 10},
        )
        self.assertEqual(status, 400)

        status, _, _ = self._call("PATCH", "/api/orders/ORD-MISSING", {"status": "DELIVERED"})
        self.assertEqual(status, 404)

    def test_prometheus_metrics_and_stress_endpoint(self) -> None:
        status, body, _ = self._call("POST", "/api/stress", {"duration_ms": 60})
        self.assertEqual(status, 200)
        self.assertGreater(json.loads(body)["iterations"], 0)

        status, metrics_text, _ = self._call("GET", "/metrics")
        self.assertEqual(status, 200)
        self.assertIn("shoppulse_orders_total", metrics_text)
        self.assertIn("shoppulse_http_requests_total", metrics_text)


if __name__ == "__main__":
    unittest.main()
