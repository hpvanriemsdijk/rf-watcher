from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RFW_", env_file=".env", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./rfwatcher.db"
    mock_mode: bool = True
    # If true: wipe demo tables and reload mock seed on startup (mock mode only).
    mock_reseed: bool = False
    kismet_url: str = "http://127.0.0.1:2501"
    kismet_username: str = "kismet"
    kismet_password: str = "kismet"
    poll_interval_seconds: int = 8
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    mqtt_enabled: bool = False
    """In range = last_seen within this many minutes."""
    in_range_minutes: int = 5


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


settings = Settings()
