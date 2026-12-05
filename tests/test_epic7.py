from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from portfolio_management.config import (
    DEFAULT_DATABASE_PATH,
    DiscordWebhookConfigurationWarning,
    load_settings,
    save_settings,
)
from portfolio_management.db.base import Base
from portfolio_management.db.models import PortfolioAlert


def test_missing_discord_webhook_warns_without_crashing(monkeypatch) -> None:
    monkeypatch.setattr("portfolio_management.config.load_dotenv", lambda: None)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    with pytest.warns(
        DiscordWebhookConfigurationWarning,
        match="Discord notifications are disabled",
    ):
        settings = load_settings()

    assert settings.discord_webhook_url is None


def test_discord_webhook_requires_an_absolute_https_url(monkeypatch) -> None:
    monkeypatch.setattr("portfolio_management.config.load_dotenv", lambda: None)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "http://discord.com/api/webhooks/1/token")

    with pytest.warns(
        DiscordWebhookConfigurationWarning,
        match="absolute HTTPS URL",
    ):
        settings = load_settings()

    assert settings.discord_webhook_url is None


def test_valid_discord_webhook_is_loaded(monkeypatch) -> None:
    webhook_url = "https://discord.com/api/webhooks/1/token"
    monkeypatch.setattr("portfolio_management.config.load_dotenv", lambda: None)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", webhook_url)

    settings = load_settings()

    assert settings.discord_webhook_url == webhook_url


def test_sensitive_settings_are_stored_encrypted(monkeypatch, tmp_path) -> None:
    settings_path = tmp_path / "settings.json"
    secrets_path = tmp_path / "secrets.json"
    secret_key_path = tmp_path / "secrets.key"
    monkeypatch.setattr("portfolio_management.config.SETTINGS_PATH", settings_path)
    monkeypatch.setattr("portfolio_management.config.SECRETS_PATH", secrets_path)
    monkeypatch.setattr("portfolio_management.config.SECRET_KEY_PATH", secret_key_path)
    monkeypatch.setattr("portfolio_management.config.load_dotenv", lambda: None)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)

    with pytest.warns(DiscordWebhookConfigurationWarning):
        save_settings(
            discord_webhook_url="https://discord.com/api/webhooks/1/token",
            nvidia_api_key="nvapi-test-secret",
        )

    encrypted_text = secrets_path.read_text(encoding="utf-8")
    assert "nvapi-test-secret" not in encrypted_text
    assert "discord.com/api/webhooks/1/token" not in encrypted_text

    settings = load_settings()
    assert settings.discord_webhook_url == "https://discord.com/api/webhooks/1/token"
    assert settings.nvidia_api_key == "nvapi-test-secret"


def test_portfolio_alert_schema_defaults_and_unique_hash() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)

    columns = {column["name"]: column for column in inspect(engine).get_columns("portfolio_alerts")}
    assert set(columns) == {
        "id",
        "alert_hash",
        "timestamp",
        "alert_type",
        "message",
        "is_acknowledged",
    }
    assert columns["is_acknowledged"]["default"] == "0"

    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO portfolio_alerts (alert_hash, alert_type, message)
                VALUES ('event-hash', 'PRICE_DROP', 'Price dropped')
                """
            )
        )

    with Session(engine) as session:
        alert = session.scalar(select(PortfolioAlert))

    assert alert is not None
    assert isinstance(alert.timestamp, datetime)
    assert alert.is_acknowledged is False

    with pytest.raises(IntegrityError):
        with Session(engine) as session:
            session.add(
                PortfolioAlert(
                    alert_hash="event-hash",
                    alert_type="DRIFT",
                    message="Allocation drifted",
                )
            )
            session.commit()


def test_default_database_path_uses_user_home_directory(monkeypatch) -> None:
    monkeypatch.setattr("portfolio_management.config.load_dotenv", lambda *args, **kwargs: None)
    assert DEFAULT_DATABASE_PATH == Path.home() / ".portfolio_management" / "portfolio_management.sqlite3"

    monkeypatch.delenv("DATABASE_PATH", raising=False)
    assert load_settings().database_path == DEFAULT_DATABASE_PATH

    monkeypatch.setenv("DATABASE_PATH", "   ")
    assert load_settings().database_path == DEFAULT_DATABASE_PATH


def test_theme_contrast_and_tab_styles(monkeypatch, tmp_path) -> None:
    from portfolio_management.app import APP_THEME_CSS, _build_theme, build_app

    theme = _build_theme("Soft")
    assert theme.body_background_fill != "#ffffff"
    assert theme.body_text_color == "#f8fafc"
    assert theme.body_text_color_dark == "#f8fafc"

    for selector in (
        ".tab-nav button",
        'button[role="tab"]',
        ".tab-nav button.selected",
        'button[role="tab"][aria-selected="true"]',
        ".theme-base",
        ".theme-soft",
        ".theme-monochrome",
        ".theme-glass",
        ".theme-ocean",
    ):
        assert selector in APP_THEME_CSS
    assert "--tracker-accent-text: #111827;" in APP_THEME_CSS

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "theme_check.sqlite3"))
    app = build_app()
    assert "portfolio_tracker_theme" in (app.head or "")
