"""The worker settings: a secret per tenant, a folder for pending results, the voice, and no
database."""

from pathlib import Path

import pytest

from agilina_agent.infrastructure.settings import DEFAULT_PENDING_DIR, Settings


def _settings() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_the_worker_secret_of_a_tenant_is_read_from_its_own_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGILINA_TENANT_ACME_KEYCLOAK_WORKER_SECRET", "acme-secret")
    monkeypatch.setenv("AGILINA_TENANT_ECOMODA_KEYCLOAK_WORKER_SECRET", "ecomoda-secret")

    settings = _settings()

    assert settings.worker_secret("acme").get_secret_value() == "acme-secret"
    assert settings.worker_secret("ecomoda").get_secret_value() == "ecomoda-secret"
    assert "acme-secret" not in repr(settings.worker_secret("acme"))


def test_a_tenant_without_a_secret_has_an_empty_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGILINA_TENANT_INITECH_KEYCLOAK_WORKER_SECRET", raising=False)

    assert _settings().worker_secret("initech").get_secret_value() == ""


@pytest.mark.parametrize("value", [None, ""])
def test_the_pending_folder_defaults_to_the_repository_data_folder(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("AGILINA_AGENT_PENDING_DIR", raising=False)
    else:
        monkeypatch.setenv("AGILINA_AGENT_PENDING_DIR", value)

    assert _settings().agent_pending_dir == DEFAULT_PENDING_DIR
    assert DEFAULT_PENDING_DIR.parts[-3:] == ("infra", "datos", "agent-pending")


def test_the_pending_folder_can_be_moved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AGILINA_AGENT_PENDING_DIR", str(tmp_path))

    assert _settings().agent_pending_dir == tmp_path


def test_the_worker_has_no_database_setting() -> None:
    assert not [name for name in Settings.model_fields if "database" in name or "db" in name]


def test_the_elevenlabs_key_is_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGILINA_ELEVENLABS_API_KEY", "sk_elevenlabs")

    settings = _settings()

    assert settings.elevenlabs_api_key.get_secret_value() == "sk_elevenlabs"
    assert "sk_elevenlabs" not in repr(settings)


def test_the_voice_uses_eleven_v4_turbo_unless_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AGILINA_ELEVENLABS_MODEL", raising=False)
    assert _settings().elevenlabs_model == "eleven_v4_turbo"

    monkeypatch.setenv("AGILINA_ELEVENLABS_MODEL", "eleven_flash_v2_5")
    assert _settings().elevenlabs_model == "eleven_flash_v2_5"


def test_without_configuration_the_worker_asks_speaches_for_the_local_model_without_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for key in ("AGILINA_STT_URL", "AGILINA_STT_MODEL", "AGILINA_STT_VOCABULARY"):
        monkeypatch.delenv(key, raising=False)

    settings = _settings()

    assert settings.stt_url == "http://localhost:8001"
    assert settings.stt_model == "Systran/faster-whisper-small"
    assert settings.stt_vocabulary == ""


def test_without_configuration_there_is_no_development_trigger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AGILINA_DEV_START_DAILY_AFTER_SECONDS", raising=False)
    monkeypatch.setenv("AGILINA_ENVIRONMENT", "local")

    assert _settings().dev_start_daily_after() is None


@pytest.mark.parametrize("value", ["", None])
def test_an_empty_development_trigger_is_no_trigger(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    monkeypatch.setenv("AGILINA_ENVIRONMENT", "local")
    if value is None:
        monkeypatch.delenv("AGILINA_DEV_START_DAILY_AFTER_SECONDS", raising=False)
    else:
        monkeypatch.setenv("AGILINA_DEV_START_DAILY_AFTER_SECONDS", value)

    assert _settings().dev_start_daily_after_seconds is None


def test_the_development_trigger_is_honoured_locally(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGILINA_ENVIRONMENT", "local")
    monkeypatch.setenv("AGILINA_DEV_START_DAILY_AFTER_SECONDS", "7.5")

    assert _settings().dev_start_daily_after() == 7.5


def test_the_development_trigger_is_ignored_outside_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGILINA_ENVIRONMENT", "cloud")
    monkeypatch.setenv("AGILINA_DEV_START_DAILY_AFTER_SECONDS", "7.5")

    settings = _settings()

    assert settings.dev_start_daily_after_seconds == 7.5
    assert settings.dev_start_daily_after() is None
