"""Concurrent load generator to trigger Kubernetes HPA autoscaling during demos."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import time
from urllib.request import Request, urlopen


def send_burst(base_url: str, duration_ms: int) -> str:
    req = Request(
        f"{base_url.rstrip('/')}/api/stress",
        data=json.dumps({"duration_ms": duration_ms}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=10) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        return str(payload.get("pod", "unknown"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate CPU load to demonstrate K8s HPA scaling")
    parser.add_argument("--url", default="http://localhost:30080", help="Target ShopPulse URL")
    parser.add_argument("--requests", type=int, default=80, help="Total stress requests")
    parser.add_argument("--concurrency", type=int, default=12, help="Parallel worker threads")
    parser.add_argument("--duration-ms", type=int, default=400, help="CPU burst per request (ms)")
    args = parser.parse_args()

    started = time.perf_counter()
    pods = Counter()
    errors = 0

    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(send_burst, args.url, args.duration_ms) for _ in range(args.requests)]
        for fut in futures:
            try:
                pods[fut.result()] += 1
            except Exception as exc:  # noqa: BLE001
                errors += 1
                print(f"[WARN] Request failed: {exc}")

    elapsed = round(time.perf_counter() - started, 2)
    print(f"\nCompleted {args.requests} requests in {elapsed}s (errors={errors})")
    print("Traffic distribution across Kubernetes pods:")
    for pod, count in pods.most_common():
        print(f"  - {pod}: {count} requests")


if __name__ == "__main__":
    main()
