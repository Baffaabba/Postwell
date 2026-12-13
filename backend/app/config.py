from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Postwell"
    environment: str = "development"
    secret_key: str = "change-me-in-production-please-use-a-long-random-string"
    database_url: str = "sqlite:///./postwell.db"
    # Public URL of this server, used for OAuth callbacks, media links and short links.
    public_base_url: str = ""
    # Render fills this in by itself, so PUBLIC_BASE_URL can stay empty there.
    render_external_url: str = ""
    # Set by Vercel on its servers.
    vercel: str = ""
    vercel_project_production_url: str = ""
    # Secret for /api/cron/run, the address a timer calls to publish due posts on serverless hosts.
    cron_secret: str = ""
    # Where the browser app lives. Same as public_base_url when the API serves the app.
    frontend_url: str = ""
    cors_origins: str = "http://localhost:5173"
    access_token_minutes: int = 60 * 24 * 7
    allow_signup: bool = True
    # Comma separated emails that become platform admins when they sign up.
    # When empty, the very first account on the server becomes the admin.
    admin_emails: str = ""

    # Background jobs inside the web process (good for one free server).
    run_scheduler: bool = True
    scheduler_interval_seconds: int = 30
    sync_interval_minutes: int = 15

    # Media storage: "local" or "s3" (any S3 compatible store such as Cloudflare R2 or MinIO).
    storage_backend: str = "local"
    media_dir: str = "./media"
    max_upload_mb: int = 200
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "auto"
    s3_public_base_url: str = ""
    # "path" works with Supabase Storage, Cloudflare R2 and MinIO.
    s3_addressing_style: str = "path"

    # Default AI settings. Each workspace can override these in Settings > AI.
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_model: str = ""

    # Optional brain response check service (see neuro-scorer/).
    neuro_scorer_url: str = ""

    # Platform app keys. Leave empty for platforms you do not use.
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_webhook_verify_token: str = ""
    graph_api_version: str = "v23.0"
    threads_app_id: str = ""
    threads_app_secret: str = ""
    x_client_id: str = ""
    x_client_secret: str = ""
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    linkedin_version: str = "202511"
    linkedin_include_orgs: bool = False
    tiktok_privacy_level: str = ""
    youtube_privacy: str = "public"
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""

    # Payments webhooks
    paystack_secret_key: str = ""

    @property
    def app_url(self) -> str:
        return (self.frontend_url or self.base_url).rstrip("/")

    @property
    def base_url(self) -> str:
        vercel = f"https://{self.vercel_project_production_url}" if self.vercel_project_production_url else ""
        return (self.public_base_url or self.render_external_url or vercel or "http://localhost:8000").rstrip("/")

    @property
    def on_vercel(self) -> bool:
        return self.vercel == "1"

    @property
    def admin_email_list(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def media_path(self) -> Path:
        # Serverless hosts only allow writing under /tmp. Use S3 storage there to keep files.
        p = Path("/tmp/postwell-media") if self.on_vercel else Path(self.media_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
