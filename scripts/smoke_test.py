"""Post-deployment smoke test used by Jenkins and GitHub Actions."""

import json
import sys
from urllib.request import Request, urlopen


def check(base_url: str) -> None:
    base = base_url.rstrip("/")
    for endpoint in ("/healthz", "/readyz", "/api/info", "/metrics"):
        with urlopen(f"{base}{endpoint}", timeout=5) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Smoke check failed on {endpoint}: HTTP {resp.status}")
            print(f"[OK] GET {endpoint} -> {resp.status}")

    req = Request(
        f"{base}/api/orders",
        data=json.dumps(
            {
                "customer_name": "CI Smoke Bot",
                "product_sku": "JENKINS-PIPE-01",
                "quantity": 1,
                "unit_price": 19.99,
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=5) as resp:
        if resp.status != 201:
            raise RuntimeError(f"Smoke POST /api/orders failed: HTTP {resp.status}")
        payload = json.loads(resp.read().decode("utf-8"))
        print(f"[OK] POST /api/orders -> created {payload['order']['id']} on pod {payload['pod']}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
    check(target)
