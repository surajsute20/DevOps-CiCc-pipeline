"""12-Factor App configuration loaded from environment variables."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "ShopPulse")
    app_version: str = os.getenv("APP_VERSION", "1.0.0")
    environment: str = os.getenv("ENVIRONMENT", "development")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8080"))
    db_path: str = os.getenv("DB_PATH", "/tmp/shoppulse.db" if os.name != "nt" else "shoppulse.db")
    pod_name: str = os.getenv("HOSTNAME", os.getenv("COMPUTERNAME", "local-node"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "ShopPulse"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        environment=os.getenv("ENVIRONMENT", "development"),
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8080")),
        db_path=os.getenv("DB_PATH", "/tmp/shoppulse.db" if os.name != "nt" else "shoppulse.db"),
        pod_name=os.getenv("HOSTNAME", os.getenv("COMPUTERNAME", "local-node")),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
