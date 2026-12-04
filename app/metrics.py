"""Thread-safe Prometheus text-format metrics collector."""

from collections import defaultdict
import threading
import time


class MetricsRegistry:
    """Tracks HTTP requests, latency, and order metrics in Prometheus exposition format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._start_time = time.monotonic()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._http_duration_sum: dict[str, float] = defaultdict(float)
        self._http_duration_count: dict[str, int] = defaultdict(int)
        self._orders_created_total = 0
        self._stress_runs_total = 0

    def observe_request(self, method: str, path: str, status: int, duration_seconds: float) -> None:
        with self._lock:
            self._http_requests[(method, path, status)] += 1
            self._http_duration_sum[path] += duration_seconds
            self._http_duration_count[path] += 1

    def inc_orders_created(self) -> None:
        with self._lock:
            self._orders_created_total += 1

    def inc_stress_runs(self) -> None:
        with self._lock:
            self._stress_runs_total += 1

    def snapshot(self) -> dict:
        with self._lock:
            total_requests = sum(self._http_requests.values())
            total_errors = sum(
                count for (_, _, status), count in self._http_requests.items() if status >= 500
            )
            return {
                "uptime_seconds": round(time.monotonic() - self._start_time, 2),
                "total_requests": total_requests,
                "total_errors": total_errors,
                "orders_created_in_session": self._orders_created_total,
                "stress_runs": self._stress_runs_total,
            }

    def render_prometheus(self, total_orders_in_db: int, total_revenue: float) -> str:
        lines = [
            "# HELP shoppulse_uptime_seconds Seconds since the service started.",
            "# TYPE shoppulse_uptime_seconds gauge",
            f"shoppulse_uptime_seconds {time.monotonic() - self._start_time:.3f}",
            "# HELP shoppulse_orders_total Total persisted orders in database.",
            "# TYPE shoppulse_orders_total gauge",
            f"shoppulse_orders_total {total_orders_in_db}",
            "# HELP shoppulse_revenue_total Total order revenue in USD.",
            "# TYPE shoppulse_revenue_total gauge",
            f"shoppulse_revenue_total {total_revenue:.2f}",
            "# HELP shoppulse_orders_created_total Orders created since container boot.",
            "# TYPE shoppulse_orders_created_total counter",
        ]
        with self._lock:
            lines.append(f"shoppulse_orders_created_total {self._orders_created_total}")
            lines.extend([
                "# HELP shoppulse_http_requests_total Total HTTP requests processed.",
                "# TYPE shoppulse_http_requests_total counter",
            ])
            for (method, path, status), count in sorted(self._http_requests.items()):
                lines.append(
                    f'shoppulse_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
                )
            lines.extend([
                "# HELP shoppulse_http_request_duration_seconds_sum Total HTTP request duration in seconds.",
                "# TYPE shoppulse_http_request_duration_seconds_sum counter",
            ])
            for path, total_dur in sorted(self._http_duration_sum.items()):
                lines.append(
                    f'shoppulse_http_request_duration_seconds_sum{{path="{path}"}} {total_dur:.6f}'
                )
            lines.extend([
                "# HELP shoppulse_http_request_duration_seconds_count Total HTTP request count per path.",
                "# TYPE shoppulse_http_request_duration_seconds_count counter",
            ])
            for path, count in sorted(self._http_duration_count.items()):
                lines.append(
                    f'shoppulse_http_request_duration_seconds_count{{path="{path}"}} {count}'
                )
        return "\n".join(lines) + "\n"
