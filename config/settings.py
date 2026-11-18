from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str = Field(default="", env="ANTHROPIC_API_KEY")

    # Apollo
    apollo_api_key: str = Field(default="", env="APOLLO_API_KEY")
    apollo_daily_credit_limit: int = Field(default=200, env="APOLLO_DAILY_CREDIT_LIMIT")
    apollo_monthly_credit_limit: int = Field(default=5000, env="APOLLO_MONTHLY_CREDIT_LIMIT")
    apollo_credit_alert_pct: float = Field(default=0.8, env="APOLLO_CREDIT_ALERT_PCT")
    credit_limit: int = Field(default=5000, env="CREDIT_LIMIT")

    # Lusha
    lusha_api_key: str = Field(default="", env="LUSHA_API_KEY")

    # Database
    database_url: str = Field(default=f"sqlite:///{BASE_DIR}/data/leadgen.db", env="DATABASE_URL")

    # App
    app_env: str = Field(default="development", env="APP_ENV")
    secret_key: str = Field(default="dev-secret-key", env="SECRET_KEY")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    # Pipeline
    scrape_interval_hours: int = Field(default=24, env="SCRAPE_INTERVAL_HOURS")
    enrich_batch_size: int = Field(default=50, env="ENRICH_BATCH_SIZE")
    max_leads_per_run: int = Field(default=500, env="MAX_LEADS_PER_RUN")

    # Email
    smtp_host: str = Field(default="smtp.gmail.com", env="SMTP_HOST")
    smtp_port: int = Field(default=587, env="SMTP_PORT")
    smtp_user: str = Field(default="", env="SMTP_USER")
    smtp_password: str = Field(default="", env="SMTP_PASSWORD")
    report_recipients: str = Field(default="", env="REPORT_RECIPIENTS")

    # Dashboard
    dashboard_host: str = Field(default="0.0.0.0", env="DASHBOARD_HOST")
    dashboard_port: int = Field(default=5000, env="DASHBOARD_PORT")
    dashboard_debug: bool = Field(default=False, env="DASHBOARD_DEBUG")

    # Claude model
    claude_model: str = "claude-sonnet-4-6"

    @property
    def report_recipients_list(self) -> list[str]:
        return [r.strip() for r in self.report_recipients.split(",") if r.strip()]

    class Config:
        env_file = BASE_DIR / ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
