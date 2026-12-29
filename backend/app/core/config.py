from __future__ import annotations

import re
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[3]

# Known development/default values that must never reach production.
_DEV_JWT_SECRETS = {
    "dev-only-change-in-production-hasaki-dss-v1",
    "CHANGE_ME_TO_STRONG_RANDOM_SECRET",
    "change-me",
    "changeme",
    "secret",
    "dev-secret",
}
_DEV_DB_PASSWORDS = {
    "hasaki_dev_change_me",
    "CHANGE_ME",
    "change_me",
    "changeme",
    "postgres",
    "password",
    "secret",
}
_DEV_SEED_PASSWORDS = {
    "Hasaki@123",
    "Admin@123",
    "CHANGE_ME",
    "CHANGE_ME_SEED_PASSWORD",
    "change_me",
    "changeme",
    "password",
}
_PLACEHOLDER_TOKENS = ("change_me", "change-me", "changeme", "replace_me", "dev-only", "placeholder")
_ALLOWED_JWT_ALGORITHMS = {"HS256", "HS384", "HS512"}
_PRODUCTION_ENV_NAMES = {"production", "prod"}


def _looks_like_placeholder(value: str) -> bool:
    lowered = (value or "").strip().lower()
    return not lowered or any(tok in lowered for tok in _PLACEHOLDER_TOKENS)


def _extract_db_password(database_url: str) -> str:
    # postgresql+psycopg://user:password@host:port/db (URL-encoded or raw)
    match = re.match(r"^[a-zA-Z0-9+.\-]+://[^:/@]+:([^@]*)@", database_url or "")
    return match.group(1) if match else ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_REPO_ROOT / ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://hasaki:hasaki_dev_change_me@localhost:5432/hasaki_dss"
    jwt_secret_key: str = "dev-only-change-in-production-hasaki-dss-v1"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    active_run_id: str = "RUN_20261224_233851_HN_SITE_DEFAULT"
    artifacts_dir: str = str(_REPO_ROOT / "artifacts_v31")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    environment: str = "local"

    # Seed accounts (local dev defaults only — rejected in production).
    seed_cat_password: str = "Hasaki@123"
    seed_mkt_password: str = "Hasaki@123"
    seed_admin_password: str = "Admin@123"

    @property
    def environment_normalized(self) -> str:
        return (self.environment or "local").strip().lower()

    @property
    def is_production(self) -> bool:
        return self.environment_normalized in _PRODUCTION_ENV_NAMES

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def artifacts_path(self) -> Path:
        raw = Path(self.artifacts_dir)
        return raw if raw.is_absolute() else (_REPO_ROOT / raw).resolve()

    @model_validator(mode="after")
    def _validate_security(self) -> "Settings":
        alg = (self.jwt_algorithm or "").strip().upper()
        if alg not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"JWT_ALGORITHM không hợp lệ: {self.jwt_algorithm!r} (chỉ chấp nhận HS256/HS384/HS512)."
            )
        if not (1 <= int(self.jwt_expire_minutes) <= 24 * 60):
            raise ValueError("JWT_EXPIRE_MINUTES phải trong khoảng 1–1440 phút.")

        if not self.is_production:
            return self

        errors: list[str] = []

        jwt_secret = (self.jwt_secret_key or "").strip()
        if (
            len(jwt_secret) < 32
            or jwt_secret.lower() in {s.lower() for s in _DEV_JWT_SECRETS}
            or _looks_like_placeholder(jwt_secret)
        ):
            errors.append(
                "JWT_SECRET_KEY phải là chuỗi bí mật mạnh >= 32 ký tự, không dùng giá trị mặc định/placeholder."
            )

        db_password = _extract_db_password(self.database_url)
        if (
            not db_password
            or len(db_password) < 8
            or db_password.lower() in {p.lower() for p in _DEV_DB_PASSWORDS}
            or _looks_like_placeholder(db_password)
        ):
            errors.append(
                "DATABASE_URL phải chứa mật khẩu PostgreSQL mạnh (>= 8 ký tự), không dùng giá trị dev/placeholder."
            )

        for env_field, value in (
            ("SEED_CAT_PASSWORD", self.seed_cat_password),
            ("SEED_MKT_PASSWORD", self.seed_mkt_password),
            ("SEED_ADMIN_PASSWORD", self.seed_admin_password),
        ):
            v = (value or "").strip()
            if len(v) < 8 or v in _DEV_SEED_PASSWORDS or _looks_like_placeholder(v):
                errors.append(
                    f"{env_field} phải được đặt mật khẩu mạnh >= 8 ký tự, không dùng mật khẩu seed mặc định."
                )
            elif v == jwt_secret:
                errors.append(f"{env_field} không được trùng JWT_SECRET_KEY.")

        origins = self.cors_origin_list
        if not origins or any(o == "*" for o in origins):
            errors.append(
                "CORS_ORIGINS trong production phải là danh sách origin cụ thể, không được rỗng hoặc chứa '*'."
            )

        if errors:
            raise ValueError(
                "Cấu hình bảo mật production không hợp lệ (fail-fast): " + " | ".join(errors)
            )
        return self


settings = Settings()
