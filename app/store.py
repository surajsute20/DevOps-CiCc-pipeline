"""Thread-safe SQLite repository for ShopPulse orders."""

from contextlib import closing
from datetime import datetime, timezone
import sqlite3
import threading
import uuid


VALID_STATUSES = ("PENDING", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED")


class OrderStore:
    """Manages order persistence and readiness checks."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY,
                    customer_name TEXT NOT NULL,
                    product_sku TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    total_amount REAL NOT NULL,
                    status TEXT NOT NULL,
                    pod_name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            if count == 0:
                seed_orders = [
                    ("ORD-1001", "Aarav Sharma", "K8S-NODE-PRO", 2, 149.0, 298.0, "DELIVERED", "seed-init"),
                    ("ORD-1002", "Priya Verma", "DOCKER-MUG-01", 3, 24.5, 73.5, "SHIPPED", "seed-init"),
                    ("ORD-1003", "Rohan Mehta", "CLOUD-SSD-1TB", 1, 189.0, 189.0, "PROCESSING", "seed-init"),
                ]
                now = datetime.now(timezone.utc).isoformat()
                for oid, name, sku, qty, price, total, status, pod in seed_orders:
                    conn.execute(
                        """
                        INSERT INTO orders (
                            id, customer_name, product_sku, quantity, unit_price,
                            total_amount, status, pod_name, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (oid, name, sku, qty, price, total, status, pod, now),
                    )
            conn.commit()

    def health_check(self) -> bool:
        try:
            with self._lock, closing(self._connect()) as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def list_orders(self, limit: int = 50) -> list[dict]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def create_order(
        self,
        customer_name: str,
        product_sku: str,
        quantity: int,
        unit_price: float,
        pod_name: str,
    ) -> dict:
        if not customer_name or not customer_name.strip():
            raise ValueError("customer_name is required")
        if not product_sku or not product_sku.strip():
            raise ValueError("product_sku is required")
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if unit_price <= 0:
            raise ValueError("unit_price must be positive")

        order_id = f"ORD-{uuid.uuid4().hex[:6].upper()}"
        total_amount = round(quantity * unit_price, 2)
        created_at = datetime.now(timezone.utc).isoformat()
        order = {
            "id": order_id,
            "customer_name": customer_name.strip(),
            "product_sku": product_sku.strip().upper(),
            "quantity": int(quantity),
            "unit_price": round(float(unit_price), 2),
            "total_amount": total_amount,
            "status": "PROCESSING",
            "pod_name": pod_name,
            "created_at": created_at,
        }
        with self._lock, closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT INTO orders (
                    id, customer_name, product_sku, quantity, unit_price,
                    total_amount, status, pod_name, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order["id"],
                    order["customer_name"],
                    order["product_sku"],
                    order["quantity"],
                    order["unit_price"],
                    order["total_amount"],
                    order["status"],
                    order["pod_name"],
                    order["created_at"],
                ),
            )
            conn.commit()
        return order

    def update_status(self, order_id: str, new_status: str) -> dict | None:
        normalized = new_status.strip().upper()
        if normalized not in VALID_STATUSES:
            raise ValueError(f"status must be one of {', '.join(VALID_STATUSES)}")
        with self._lock, closing(self._connect()) as conn:
            cursor = conn.execute(
                "UPDATE orders SET status = ? WHERE id = ?",
                (normalized, order_id),
            )
            conn.commit()
            if cursor.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            return dict(row) if row else None

    def summary(self) -> dict:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count, COALESCE(SUM(total_amount), 0) AS revenue FROM orders"
            ).fetchone()
            return {
                "total_orders": int(row["count"]),
                "total_revenue": round(float(row["revenue"]), 2),
            }
