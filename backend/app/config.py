from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    demo_mode: bool = True
    autopilot_mode: str = "supervised"
    owner_approval_threshold_usd: int = 1500
    max_daily_outreach: int = 100
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_anon_key: str | None = None
    supabase_publishable_key: str | None = None
    # Opt-in, server-only. No outbound delivery is enabled by this setting.
    ai_drafting_enabled: bool = False
    openai_api_key: str | None = None
    openai_drafting_model: str = "gpt-4.1-mini"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
