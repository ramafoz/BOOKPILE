from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network, ip_network
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


SERVER_DIRECTORY = Path(__file__).resolve().parents[2]
DEVELOPMENT_RATE_LIMIT_SECRET = "bookpile-development-rate-limit-secret"
DEVELOPMENT_OUTBOX_SECRET = "bookpile-development-outbox-encryption-secret"
DEVELOPMENT_BACKUP_SECRET = "bookpile-development-operational-backup-encryption-secret"
TRUSTED_PROXY_PRIVATE_NETWORKS = (
    ip_network("10.0.0.0/8"),
    ip_network("172.16.0.0/12"),
    ip_network("192.168.0.0/16"),
    ip_network("127.0.0.0/8"),
    ip_network("fc00::/7"),
    ip_network("::1/128"),
)


def _is_private_use_or_loopback_network(
    network: IPv4Network | IPv6Network,
) -> bool:
    return any(
        network.version == allowed.version and network.subnet_of(allowed)
        for allowed in TRUSTED_PROXY_PRIVATE_NETWORKS
    )


class Settings(BaseSettings):
    """Process configuration supplied by the hosting environment."""

    model_config = SettingsConfigDict(
        env_prefix="BOOKPILE_SERVER_",
        env_file=SERVER_DIRECTORY / ".env",
        extra="ignore",
    )

    environment: Literal["development", "test", "staging", "production"] = (
        "development"
    )
    database_url: str = Field(
        default="postgresql+psycopg://bookpile:bookpile-dev@127.0.0.1:5432/bookpile"
    )
    sql_echo: bool = False
    deployment_revision: str = "development"
    allowed_hosts: str = ""
    trusted_proxy_cidrs: str = ""
    api_docs_enabled: bool = True
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=5, ge=0, le=100)
    database_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    error_reporting_dsn: SecretStr | None = None
    session_cookie_name: str = "bookpile_session"
    csrf_cookie_name: str = "bookpile_csrf"
    session_cookie_secure: bool = False
    public_base_url: str = "http://127.0.0.1:5174"
    admin_webauthn_enabled: bool = False
    admin_security_cases_enabled: bool = False
    admin_security_ip_reveal_enabled: bool = False
    admin_operator_email: SecretStr | None = None
    account_review_email: SecretStr | None = None
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    smtp_from_email: str = "BOOKPILE <noreply@bookpile.local>"
    smtp_starttls: bool = False
    smtp_implicit_tls: bool = False
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_timeout_seconds: int = Field(default=10, ge=1, le=60)
    email_delivery_mode: Literal["immediate", "outbox"] = "immediate"
    email_outbox_encryption_secret: SecretStr = SecretStr(DEVELOPMENT_OUTBOX_SECRET)
    email_outbox_max_attempts: int = Field(default=8, ge=1, le=20)
    email_outbox_lease_seconds: int = Field(default=120, ge=30, le=900)
    rate_limit_key_secret: str = DEVELOPMENT_RATE_LIMIT_SECRET
    defensive_limit_mode: Literal["off", "observe", "enforce"] = "off"
    general_api_limit_mode: Literal["off", "observe", "enforce"] = "off"
    general_api_attempts_per_ip_per_minute: int = Field(
        default=600, ge=60, le=10_000
    )
    mutation_user_limit_mode: Literal["off", "observe", "enforce"] = "off"
    mutation_library_limit_mode: Literal["off", "observe", "enforce"] = "off"
    mutation_attempts_per_user_per_15_minutes: int = Field(
        default=240, ge=30, le=10_000
    )
    mutation_attempts_per_library_per_15_minutes: int = Field(
        default=600, ge=60, le=20_000
    )
    bibliographic_lookup_limit_mode: Literal["off", "observe", "enforce"] = (
        "off"
    )
    bibliographic_lookup_attempts_per_user_per_hour: int = Field(
        default=180, ge=1, le=10_000
    )
    bibliographic_lookup_attempts_per_ip_per_hour: int = Field(
        default=300, ge=1, le=10_000
    )
    bibliographic_lookup_attempts_per_library_per_hour: int = Field(
        default=360, ge=1, le=20_000
    )
    cover_upload_library_limit_mode: Literal["off", "observe", "enforce"] = (
        "off"
    )
    cover_upload_attempts_per_library_per_hour: int = Field(
        default=120, ge=1, le=10_000
    )
    rearrangement_limit_mode: Literal["off", "observe", "enforce"] = "off"
    rearrangement_attempts_per_user_per_minute: int = Field(
        default=120, ge=1, le=10_000
    )
    rearrangement_attempts_per_library_per_minute: int = Field(
        default=240, ge=1, le=20_000
    )
    import_attempts_per_user_per_hour: int = Field(default=6, ge=1, le=100)
    import_attempts_per_library_per_hour: int = Field(default=12, ge=1, le=200)
    export_attempts_per_user_per_hour: int = Field(default=6, ge=1, le=100)
    export_attempts_per_library_per_hour: int = Field(default=12, ge=1, le=200)
    operation_lease_ttl_seconds: int = Field(default=120, ge=30, le=900)
    operation_lease_heartbeat_seconds: int = Field(default=30, ge=5, le=300)
    private_object_root: Path = SERVER_DIRECTORY.parent / ".bookpile-runtime" / "private-objects"
    import_staging_root: Path = SERVER_DIRECTORY.parent / ".bookpile-runtime" / "import-staging"
    import_staging_ttl_minutes: int = 30
    export_staging_root: Path = SERVER_DIRECTORY.parent / ".bookpile-runtime" / "export-staging"
    export_staging_ttl_hours: int = Field(default=24, ge=1, le=168)
    cover_max_upload_bytes: int = 12 * 1024 * 1024
    cover_max_pixels: int = 40_000_000
    cover_max_width: int = 900
    cover_max_height: int = 1400
    cover_webp_quality: int = 82
    cover_upload_attempts_per_hour: int = Field(default=30, ge=1, le=10_000)
    private_object_backend: Literal["filesystem", "s3"] = "filesystem"
    private_object_s3_endpoint_url: str | None = None
    private_object_s3_region: str | None = None
    private_object_s3_bucket: str | None = None
    private_object_s3_access_key_id: str | None = None
    private_object_s3_secret_access_key: SecretStr | None = None
    private_object_s3_prefix: str = "bookpile"
    private_object_s3_addressing_style: Literal["auto", "path", "virtual"] = "auto"
    private_object_s3_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)
    private_object_s3_read_timeout_seconds: int = Field(default=10, ge=1, le=120)
    private_object_s3_max_attempts: int = Field(default=3, ge=1, le=10)
    private_object_s3_max_connections: int = Field(default=10, ge=1, le=100)
    private_object_orphan_cleanup_mode: Literal["off", "observe", "enforce"] = (
        "off"
    )
    private_object_orphan_grace_hours: int = Field(default=24, ge=1, le=720)
    private_object_orphan_max_deletions: int = Field(default=25, ge=1, le=500)
    operational_backup_staging_root: Path = SERVER_DIRECTORY.parent / ".bookpile-runtime" / "operational-backups"
    operational_backup_encryption_secret: SecretStr = SecretStr(DEVELOPMENT_BACKUP_SECRET)
    operational_backup_encryption_key_id: str = "development"
    operational_backup_retention_days: int = Field(default=29, ge=1, le=29)
    operational_backup_s3_endpoint_url: str | None = None
    operational_backup_s3_region: str | None = None
    operational_backup_s3_bucket: str | None = None
    operational_backup_s3_access_key_id: str | None = None
    operational_backup_s3_secret_access_key: SecretStr | None = None
    operational_backup_s3_prefix: str = "bookpile-operational-backups"
    operational_backup_allow_insecure_endpoint: bool = False
    operational_backup_object_lock_enabled: bool = True

    @property
    def is_hosted(self) -> bool:
        return self.environment in {"staging", "production"}

    @property
    def public_origin(self) -> str:
        parsed = urlsplit(self.public_base_url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @property
    def admin_access_enabled(self) -> bool:
        return self.admin_webauthn_enabled and self.public_origin.startswith("https://")

    @property
    def allowed_host_values(self) -> list[str]:
        configured = [item.strip() for item in self.allowed_hosts.split(",") if item.strip()]
        if configured:
            return configured
        hostname = urlsplit(self.public_base_url).hostname
        return [hostname] if self.is_hosted and hostname else ["127.0.0.1", "localhost", "testserver"]

    @property
    def trusted_proxy_networks(self) -> list[IPv4Network | IPv6Network]:
        return [
            ip_network(item.strip(), strict=False)
            for item in self.trusted_proxy_cidrs.split(",")
            if item.strip()
        ]

    @model_validator(mode="after")
    def require_production_security_settings(self) -> "Settings":
        if self.smtp_starttls and self.smtp_implicit_tls:
            raise ValueError("SMTP STARTTLS and implicit TLS are mutually exclusive")
        if (
            self.operation_lease_heartbeat_seconds * 2
            > self.operation_lease_ttl_seconds
        ):
            raise ValueError(
                "The operation-lease heartbeat must be no more than half its TTL"
            )
        if self.is_hosted:
            if self.rate_limit_key_secret == DEVELOPMENT_RATE_LIMIT_SECRET:
                raise ValueError(
                    "Hosted environments require a private BOOKPILE_SERVER_RATE_LIMIT_KEY_SECRET"
                )
            if len(self.rate_limit_key_secret) < 32:
                raise ValueError("The hosted rate-limit secret must contain at least 32 characters")
            if not self.session_cookie_secure:
                raise ValueError(
                    "Hosted environments require BOOKPILE_SERVER_SESSION_COOKIE_SECURE=true"
                )
            parsed = urlsplit(self.public_base_url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    "Hosted environments require one HTTPS BOOKPILE_SERVER_PUBLIC_BASE_URL origin"
                )
            if parsed.path not in {"", "/"}:
                raise ValueError("The hosted public URL must not contain an application path")
            if self.api_docs_enabled:
                raise ValueError("Hosted API documentation must be disabled")
            if self.deployment_revision.strip().lower() in {"", "development", "unknown"}:
                raise ValueError("Hosted environments require an explicit deployment revision")
            if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
                raise ValueError("Hosted environments require PostgreSQL")
            if "bookpile-dev" in self.database_url:
                raise ValueError("Hosted environments cannot use the development database credential")
            hosts = self.allowed_host_values
            if "*" in hosts:
                raise ValueError("Hosted environments cannot trust every Host header")
            if parsed.hostname not in hosts:
                raise ValueError("Hosted allowed hosts must include the public hostname")
            if any("://" in host or "/" in host for host in hosts):
                raise ValueError("Allowed hosts contain hostnames only, without scheme or path")
            try:
                trusted_proxy_networks = self.trusted_proxy_networks
            except ValueError as exc:
                raise ValueError("Trusted proxy CIDRs must contain valid IP networks") from exc
            if not trusted_proxy_networks:
                raise ValueError("Hosted environments require at least one trusted proxy CIDR")
            if any(
                not _is_private_use_or_loopback_network(network)
                for network in trusted_proxy_networks
            ):
                raise ValueError(
                    "Hosted trusted proxy CIDRs must use RFC 1918, IPv6 ULA, "
                    "or loopback networks"
                )
            if self.private_object_backend != "s3":
                raise ValueError("Hosted environments require private S3-compatible object storage")
            if (
                self.email_outbox_encryption_secret.get_secret_value()
                == DEVELOPMENT_OUTBOX_SECRET
                or len(self.email_outbox_encryption_secret.get_secret_value()) < 32
            ):
                raise ValueError("Hosted environments require a private outbox encryption secret")
            if not (self.smtp_starttls or self.smtp_implicit_tls):
                raise ValueError("Hosted SMTP delivery requires encrypted transport")
            if not self.smtp_username or not self.smtp_password:
                raise ValueError("Hosted SMTP delivery requires authentication")
            if self.email_delivery_mode != "outbox":
                raise ValueError("Hosted email delivery requires the durable outbox")
        if self.error_reporting_dsn:
            reporting_dsn = urlsplit(
                self.error_reporting_dsn.get_secret_value()
            )
            if reporting_dsn.scheme != "https" or not reporting_dsn.hostname:
                raise ValueError("The error-reporting DSN must use HTTPS")
        if self.private_object_backend == "s3":
            required = {
                "HTTPS endpoint": self.private_object_s3_endpoint_url,
                "region": self.private_object_s3_region,
                "bucket": self.private_object_s3_bucket,
                "access key": self.private_object_s3_access_key_id,
                "secret key": (
                    self.private_object_s3_secret_access_key.get_secret_value()
                    if self.private_object_s3_secret_access_key
                    else None
                ),
            }
            missing = [name for name, value in required.items() if not value or not value.strip()]
            if missing:
                raise ValueError(f"S3 private storage requires: {', '.join(missing)}")
            endpoint = self.private_object_s3_endpoint_url or ""
            parsed_endpoint = urlsplit(endpoint)
            if (
                parsed_endpoint.scheme != "https"
                or not parsed_endpoint.hostname
                or parsed_endpoint.username
                or parsed_endpoint.password
                or parsed_endpoint.path not in {"", "/"}
                or parsed_endpoint.query
                or parsed_endpoint.fragment
            ):
                raise ValueError("The S3 endpoint must be one HTTPS origin")
            bucket = self.private_object_s3_bucket or ""
            if "/" in bucket or "://" in bucket:
                raise ValueError("The S3 bucket setting must contain one bucket name")
            prefix = self.private_object_s3_prefix.strip("/")
            if not prefix or any(part in {"", ".", ".."} for part in prefix.split("/")):
                raise ValueError("The S3 object prefix must be a safe non-empty path")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
