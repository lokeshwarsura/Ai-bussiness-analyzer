"""Settings. Every address, secret and limit comes from the environment."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

LOCAL_ONLY_PREFIX = "local-only"


def role_of(database_url: str) -> str:
    """The database role in an address. A shared pooler, such as the one of Supabase,
    wants `role.project` as the user name."""
    return make_url(database_url).username.partition(".")[0]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # Three connections, three levels of access. Only migrations use the owner.
    database_url: str
    worker_database_url: str
    owner_database_url: str | None = None
    auth_database_url: str | None = None
    # Refuses to start when a connection is not encrypted with a checked certificate.
    require_database_tls: bool = False
    # How long one query may take: for a person who waits, and in the worker.
    query_seconds: int = 30
    worker_query_seconds: int = 900
    # Connections each process may keep open. It may open as many again when busy.
    database_connections: int = 10

    # Sign-in service. Set exactly one of the two verification methods.
    auth_issuer: str
    auth_audience: str = "authenticated"
    auth_jwks_url: str | None = None
    auth_jwt_secret: str | None = None

    max_upload_bytes: int = 25 * 1024 * 1024
    max_upload_rows: int = 200_000
    max_uploads_per_hour: int = 60
    # Files that are read at the same time. Each is held in memory meanwhile.
    uploads_at_once: int = 4
    # The files of one company together. They are kept, so that figures can be traced.
    max_company_bytes: int = 500 * 1024 * 1024
    # Every company has its own limits, so their number has one too.
    max_companies_per_person: int = 10
    max_new_companies_per_day: int = 20
    max_invitations_per_hour: int = 30
    max_reports_per_hour: int = 30
    max_stored_errors: int = 1_000
    # On a small server a very large file must fail alone, not take the server down.
    worker_memory_mb: int | None = None

    # Mail for invitations, as "host:port". Without it owners tell people themselves.
    mail_server: str | None = None
    mail_security: Literal["starttls", "tls", "none"] = "starttls"
    mail_user: str | None = None
    mail_password: SecretStr | None = None
    mail_from: str | None = None
    # The address that people open in the browser.
    public_url: str | None = None

    # The assistant. Without a key it stays switched off for everybody. With both,
    # Gemini answers.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_backup_models: str = "gemini-3.5-flash-lite,gemini-3.6-flash"
    """Asked in this order while the first is busy, slow or used up. Each has its own
    limits. The small one is first, because it has room when the others do not. Empty
    for none."""
    gemini_paid: bool = False
    """Whether the key belongs to a project with billing. Google uses what it gets
    with a free key to improve its products, and the screens have to say so."""
    anthropic_api_key: SecretStr | None = None
    assistant_model: str = "claude-opus-5-6"
    max_questions_per_hour: int = 60
    questions_at_once: int = 3

    @field_validator("mail_server", "mail_user", "mail_from", "public_url")
    @classmethod
    def no_empty_line(cls, value: str | None) -> str | None:
        return value if value and value.strip() else None

    @field_validator("gemini_api_key", "anthropic_api_key")
    @classmethod
    def no_empty_key(cls, value: SecretStr | None) -> SecretStr | None:
        """An empty line in a settings file is not a key."""
        return value if value and value.get_secret_value().strip() else None

    @model_validator(mode="after")
    def check_sign_in(self) -> "Settings":
        if bool(self.auth_jwks_url) == bool(self.auth_jwt_secret):
            raise ValueError("Set exactly one of AUTH_JWKS_URL or AUTH_JWT_SECRET.")
        if self.auth_jwt_secret and len(self.auth_jwt_secret) < 32:
            raise ValueError("AUTH_JWT_SECRET must be at least 32 characters.")
        if self.environment == "production":
            if (self.auth_jwt_secret or "").startswith(LOCAL_ONLY_PREFIX):
                raise ValueError("The local sign-in secret cannot be used in production.")
            for url in (self.database_url, self.worker_database_url):
                if LOCAL_ONLY_PREFIX in url:
                    raise ValueError("The local database password cannot be used in production.")
        if self.mail_server:
            if not (self.mail_from and self.public_url):
                raise ValueError("MAIL_SERVER needs MAIL_FROM and PUBLIC_URL too.")
            if self.mail_user and not self.mail_password:
                raise ValueError("MAIL_USER needs MAIL_PASSWORD too.")
            if self.environment == "production" and self.mail_security == "none":
                raise ValueError("In production, mail has to be encrypted. Set MAIL_SECURITY.")
        if self.require_database_tls:
            for url in (self.database_url, self.worker_database_url, self.owner_database_url):
                if url and make_url(url).query.get("sslmode") != "verify-full":
                    raise ValueError("Every database address needs sslmode=verify-full.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
