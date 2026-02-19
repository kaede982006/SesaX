from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


class ConfigError(RuntimeError):
    pass


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer (got {raw!r})") from exc


@dataclass(frozen=True, slots=True)
class Config:
    discord_token: str
    request_secret: str
    root_dir: Path
    danger_threshold: int
    request_poll_seconds: int

    @staticmethod
    def from_env() -> "Config":
        discord_token = os.getenv("DISCORD_TOKEN", "").strip()
        if not discord_token:
            raise ConfigError("DISCORD_TOKEN is required")

        request_secret = os.getenv("SAESSAK_REQUEST_SECRET", "").strip()
        if not request_secret:
            raise ConfigError("SAESSAK_REQUEST_SECRET is required")

        root_dir_raw = os.getenv("SAESSAK_ROOT", "./data/RootNode").strip()
        root_dir = Path(root_dir_raw).expanduser().resolve()

        danger_threshold = _get_int("SAESSAK_DANGER_THRESHOLD", 5)
        request_poll_seconds = _get_int("SAESSAK_REQUEST_POLL_SECONDS", 2)
        if request_poll_seconds <= 0:
            raise ConfigError("SAESSAK_REQUEST_POLL_SECONDS must be > 0")

        return Config(
            discord_token=discord_token,
            request_secret=request_secret,
            root_dir=root_dir,
            danger_threshold=danger_threshold,
            request_poll_seconds=request_poll_seconds,
        )

