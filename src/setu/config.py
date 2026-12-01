from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setu.risk.engine import RiskLimits, preservation_limits
from setu.strategy.costs import CostSchedule


class Settings(BaseSettings):
    """Environment configuration. Secrets are read from the environment, never from code."""

    model_config = SettingsConfigDict(
        env_prefix="SETU_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./data/setu.db"
    timezone: str = "Asia/Kolkata"
    trading_mode: str = "paper"
    live_trading_enabled: bool = False
    compliance_checklist_complete: bool = False
    # Release token for the kill switch. Blank rejects release. There is no built-in default.
    operator_authorisation: str = Field(default="", repr=False)
    # Desk login. Both username and password must be set, or a bearer token, or both.
    # Blank values fail closed inside the monitoring app. There is no built-in default.
    dashboard_username: str = ""
    dashboard_password: str = Field(default="", repr=False)
    dashboard_token: str = Field(default="", repr=False)
    # Non-secret label written on bearer-token audit rows. Never put a token here.
    dashboard_actor: str = ""
    ai_provider: str = "disabled"
    ai_monthly_budget_usd: float = 25.0
    ai_model: str = "grok-4"
    ai_prompt_version: str = "research-v1"
    ai_base_url: str = "https://api.x.ai/v1"
    # Published list prices change. These are estimates used only when the API does not return a cost.
    ai_input_usd_per_mtok: float = 5.0
    ai_output_usd_per_mtok: float = 15.0
    allow_stub_ai_entries: bool = False
    starting_equity: float = 500.0
    alert_email: str = ""
    telegram_bot_token: str = Field(default="", repr=False)
    telegram_chat_id: str = ""
    xai_api_key_field: str = Field(default="", alias="SETU_XAI_API_KEY", repr=False)

    def xai_api_key(self) -> str:
        return os.environ.get("XAI_API_KEY", "").strip() or self.xai_api_key_field.strip()

    def risk_limits(self) -> RiskLimits:
        # The desk runs the owner's preservation profile. RiskLimits() remains the 0.5% spec default.
        return preservation_limits()

    def cost_schedule(self) -> CostSchedule:
        return CostSchedule()


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_settings(settings: Settings) -> list[str]:
    """Structural checks. The mutual-fund capital cap is applied by that job, not here.

    Stock research constructs Settings(starting_equity=1_000_000). That remains valid.
    """
    issues: list[str] = []
    if settings.trading_mode not in {"paper", "live"}:
        issues.append("trading_mode_invalid")
    if settings.timezone != "Asia/Kolkata":
        issues.append("timezone_not_ist")
    if not str(settings.database_url).strip():
        issues.append("database_url_missing")
    try:
        equity = float(settings.starting_equity)
    except (TypeError, ValueError):
        equity = 0.0
    if equity <= 0:
        issues.append("starting_equity_not_positive")
    if settings.trading_mode != "paper" or settings.live_trading_enabled:
        issues.append("not_paper")
    return issues
