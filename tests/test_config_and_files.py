import os
from pathlib import Path

import pytest

from pathway_rag.config import ConfigError, load_settings
from pathway_rag.files import UnsafePathError, scan_watch_dir


def test_load_settings_defaults_and_non_mutating_dotenv(monkeypatch, tmp_path):
    for key in [
        "RAG_ENV_FILE",
        "PATHWAY_BASE_URL",
        "PATHWAY_API_KEY",
        "PATHWAY_WATCH_DIR",
        "PATHWAY_TIMEOUT_SECONDS",
        "PATHWAY_PROVIDER",
    ]:
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "PATHWAY_BASE_URL=http://127.0.0.1:8000/\nPATHWAY_TIMEOUT_SECONDS=30\nOPENAI_API_KEY=from-dotenv-key\n",
        encoding="utf-8",
    )
    settings = load_settings(env_file=env_file)
    assert settings.base_url == "http://127.0.0.1:8000"
    assert settings.timeout_seconds == 30.0
    assert settings.api_key is None
    assert settings.openai_api_key == "from-dotenv-key"
    assert "from-dotenv-key" not in repr(settings)
    assert "PATHWAY_TIMEOUT_SECONDS" not in os.environ

    example = load_settings(env_file=Path(".env.example"))
    assert example.api_key is None


@pytest.mark.parametrize(
    ("key", "value", "match"),
    [
        ("PATHWAY_BASE_URL", "ftp://127.0.0.1:8000", "PATHWAY_BASE_URL"),
        ("PATHWAY_TIMEOUT_SECONDS", "0", "PATHWAY_TIMEOUT_SECONDS"),
        ("PATHWAY_TIMEOUT_SECONDS", "nan", "PATHWAY_TIMEOUT_SECONDS"),
    ],
)
def test_load_settings_rejects_invalid_values(monkeypatch, tmp_path, key, value, match):
    monkeypatch.setenv(key, value)
    with pytest.raises(ConfigError, match=match):
        load_settings(env_file=tmp_path / ".env.missing")


def test_scan_watch_dir_enforces_containment_and_skips_hidden_or_binary(tmp_path):
    watch = tmp_path / "live"
    watch.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("SECRET", encoding="utf-8")

    ok = watch / "alerts.md"
    ok.write_text("# Alerts\nALERT-FIN-01\n", encoding="utf-8")
    (watch / ".hidden.md").write_text("hidden", encoding="utf-8")
    (watch / "raw.bin").write_bytes(b"\x00\x01")
    (watch / "alias.md").symlink_to(ok)

    found = scan_watch_dir(watch)
    assert [p.name for p in found] == ["alerts.md"]

    (watch / "escape.md").symlink_to(outside)
    with pytest.raises(UnsafePathError):
        scan_watch_dir(watch)
