"""Configuration loader (.env + environment variables)."""

from dataclasses import dataclass
import os
from pathlib import Path

DEFAULT_MIRRORS = (
    "https://annas-archive.is",
)
DEFAULT_LIBGEN_MIRRORS = (
    "https://libgen.bz",
    "https://libgen.vg",
)


def load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding existing env vars."""
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip().rstrip("/") for item in value.split(",") if item.strip())


@dataclass
class Config:
    annas_mirrors: tuple[str, ...]
    libgen_mirrors: tuple[str, ...]
    annas_email: str
    annas_password: str
    annas_secret_key: str
    opds_urls: tuple[str, ...]
    kindle_email: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    download_dir: Path

    @classmethod
    def load(cls, env_file: Path | None = None) -> "Config":
        load_dotenv(env_file or Path(".env"))
        mirrors_raw = os.environ.get("ANNAS_MIRRORS", "")
        mirrors = _split_csv(mirrors_raw) if mirrors_raw else DEFAULT_MIRRORS
        libgen_raw = os.environ.get("LIBGEN_MIRRORS", "")
        libgen_mirrors = _split_csv(libgen_raw) if libgen_raw else DEFAULT_LIBGEN_MIRRORS
        return cls(
            annas_mirrors=mirrors,
            libgen_mirrors=libgen_mirrors,
            annas_email=os.environ.get("ANNAS_EMAIL", ""),
            annas_password=os.environ.get("ANNAS_PASSWORD", ""),
            annas_secret_key=os.environ.get("ANNAS_SECRET_KEY", ""),
            opds_urls=_split_csv(os.environ.get("OPDS_URLS", "")),
            kindle_email=os.environ.get("KINDLE_EMAIL", "manuel_melo81_ytbyqv@kindle.com"),
            smtp_host=os.environ.get("SMTP_HOST", "smtp.gmail.com"),
            smtp_port=int(os.environ.get("SMTP_PORT", "587")),
            smtp_user=os.environ.get("SMTP_USER", "z4cmero@gmail.com"),
            smtp_password=os.environ.get("SMTP_PASSWORD") or os.environ.get("PASS", ""),
            download_dir=Path(os.environ.get("DOWNLOAD_DIR", "./downloads")),
        )
