import re
from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BEAST_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "BEAST"
    environment: Literal["development", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./data/beast.db"
    secret_key: str = "local-development-secret-change-me"
    log_level: str = "INFO"
    access_token_ttl_minutes: int = Field(default=60, gt=0, le=1440)
    cors_origins: list[str] = Field(default_factory=list)

    ai_provider: str = "none"
    ai_model: str | None = None
    ai_api_key: SecretStr | None = None
    ai_base_url: str | None = None

    stt_provider: str = "none"
    tts_provider: str = "none"

    integration_providers: list[str] = Field(default_factory=list)
    browser_allowed_domains: list[str] = Field(default_factory=list)

    notification_worker_enabled: bool = True
    notification_poll_seconds: int = Field(default=30, ge=5, le=3600)
    workflow_worker_enabled: bool = True
    workflow_poll_seconds: int = Field(default=60, ge=5, le=3600)
    task_stale_minutes: int = Field(default=30, ge=1, le=1440)
    backup_dir: str = "./backups"
    backup_retention_count: int = Field(default=7, ge=1, le=90)
    vapid_public_key: str | None = None
    vapid_private_key: SecretStr | None = None
    vapid_subject: str | None = None
    web_push_allowed_hosts: list[str] = Field(
        default_factory=lambda: [
            "fcm.googleapis.com",
            "push.services.mozilla.com",
            "updates.push.services.mozilla.com",
            "web.push.apple.com",
        ]
    )
    fcm_project_id: str | None = None
    fcm_service_account_path: str | None = None

    @field_validator(
        "cors_origins",
        "integration_providers",
        "browser_allowed_domains",
        "web_push_allowed_hosts",
        mode="before",
    )
    @classmethod
    def split_csv_lists(cls, value: object) -> object:
        if isinstance(value, str) and value and not value.strip().startswith("["):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.environment == "production":
            if self.secret_key.startswith("local-development"):
                raise ValueError("BEAST_SECRET_KEY must be changed before production use")
            if len(self.secret_key) < 32:
                raise ValueError("BEAST_SECRET_KEY must be at least 32 characters")
            if not self.cors_origins:
                raise ValueError("BEAST_CORS_ORIGINS must be set explicitly in production")
            for origin in self.cors_origins:
                parsed = urlparse(origin)
                if parsed.scheme != "https" or not parsed.netloc:
                    raise ValueError("BEAST_CORS_ORIGINS entries must be HTTPS URLs")
        return self

    @model_validator(mode="after")
    def validate_fcm_settings(self) -> "Settings":
        project_id = (self.fcm_project_id or "").strip()
        service_account = (self.fcm_service_account_path or "").strip()
        if bool(project_id) != bool(service_account):
            raise ValueError(
                "BEAST_FCM_PROJECT_ID and BEAST_FCM_SERVICE_ACCOUNT_PATH "
                "must be supplied together"
            )
        return self

    @model_validator(mode="after")
    def validate_vapid_settings(self) -> "Settings":
        private_key = (
            self.vapid_private_key.get_secret_value().strip()
            if self.vapid_private_key
            else ""
        )
        public_key = (self.vapid_public_key or "").strip()
        subject = (self.vapid_subject or "").strip()
        configured = any((private_key, public_key, subject))
        if not configured:
            return self
        if not all((private_key, public_key, subject)):
            raise ValueError(
                "BEAST_VAPID_PUBLIC_KEY, BEAST_VAPID_PRIVATE_KEY and "
                "BEAST_VAPID_SUBJECT must be supplied together"
            )
        if not re.fullmatch(r"[A-Za-z0-9_-]{87}", public_key):
            raise ValueError("BEAST_VAPID_PUBLIC_KEY must be an 87-character base64url key")
        if not (
            subject.startswith("mailto:")
            or (urlparse(subject).scheme == "https" and bool(urlparse(subject).netloc))
        ):
            raise ValueError("BEAST_VAPID_SUBJECT must be a mailto: address or HTTPS URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
