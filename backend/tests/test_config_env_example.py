"""`backend/.env.example` dosyasının `Settings` alanlarıyla tam eşleştiğini doğrular."""

from pathlib import Path

from flowpilot.config import Settings

ENV_EXAMPLE_PATH = Path(__file__).resolve().parents[1] / ".env.example"


def _expected_env_keys() -> set[str]:
    prefix = str(Settings.model_config.get("env_prefix", ""))
    keys: set[str] = set()
    for name, field in Settings.model_fields.items():
        if isinstance(field.validation_alias, str):
            keys.add(field.validation_alias)
        else:
            keys.add(f"{prefix}{name.upper()}")
    return keys


def _parse_env_example_keys() -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw_line in ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[key.strip()] = value.strip()
    return parsed


def test_env_example_covers_every_setting() -> None:
    expected = _expected_env_keys()
    present = set(_parse_env_example_keys())
    missing = sorted(expected - present)
    extra = sorted(present - expected)
    assert not missing, f".env.example içinde eksik ayarlar: {missing}"
    assert not extra, f".env.example içinde kodda olmayan ayarlar: {extra}"


def test_env_example_has_no_real_api_keys_or_passwords() -> None:
    parsed = _parse_env_example_keys()
    must_be_empty = (
        "GEMINI_API_KEY",
        "SUBQ_API_KEY",
        "CLOUDFLARE_ACCOUNT_ID",
        "CLOUDFLARE_API_TOKEN",
        "FLOWPILOT_ENCRYPTION_KEY",
        "FLOWPILOT_IMAP_HOST",
        "FLOWPILOT_IMAP_USER",
        "FLOWPILOT_IMAP_PASSWORD",
    )
    for key in must_be_empty:
        assert parsed.get(key) == "", f"{key} örnek dosyada boş olmalı"
