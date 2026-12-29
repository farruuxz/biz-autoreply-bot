from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    # The owner's file with prices, address, hours and FAQ.
    knowledge_file: Path = Path("knowledge.yaml")
    database_path: Path = Path("data/bot.db")

    # Telegram
    telegram_bot_token: SecretStr | None = None
    # Chat (owner's private chat or a staff group) that gets questions the bot can't answer.
    admin_chat_id: int | None = None
    # Language of the bot's messages in the admin chat: uz or ru.
    admin_lang: Literal["uz", "ru"] = "uz"
    # Public https address of the site; needed for the webhook mode. Render sets
    # RENDER_EXTERNAL_URL itself, so there it can be left empty.
    site_url: str | None = Field(
        default=None, validation_alias=AliasChoices("site_url", "render_external_url")
    )
    # Answer Telegram through a webhook inside the web server (for free hosting).
    run_bot_in_web: bool = False

    # Optional Claude
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-opus-5-6"
    llm_effort: str = "low"
    llm_max_tokens: int = 1024
    llm_timeout_seconds: float = 30.0

    # Search: below this score the bot doesn't guess and calls a person.
    min_score: float = 0.38
    top_k: int = 4

    # Web demo and /api/ask
    demo_page: bool = True
    api_token: SecretStr | None = None
    rate_limit_per_minute: int = 20

    @field_validator("anthropic_api_key", "telegram_bot_token", "api_token", mode="before")
    @classmethod
    def _empty_is_none(cls, v):
        return v or None

    @field_validator("admin_chat_id", "site_url", mode="before")
    @classmethod
    def _empty_str_is_none(cls, v):
        return None if v == "" else v

    @property
    def llm_enabled(self) -> bool:
        return self.anthropic_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
