import os
from pathlib import Path

import pytest

from pathway_rag.config import ConfigError, load_settings
from pathway_rag.files import resolve_watched_file, scan_watch_dir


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

    # An escaping symlink is skipped with a warning, so it cannot block the other files
    (watch / "escape.md").symlink_to(outside)
    with pytest.warns(UserWarning, match="outside"):
        found = scan_watch_dir(watch)
    assert [p.name for p in found] == ["alerts.md"]


@pytest.mark.filterwarnings("ignore:Skipping")
def test_resolve_watched_file_applies_the_rules_the_real_server_uses(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    watch = Path("live")
    (watch / ".git").mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    for path in [watch / "ok.md", watch / ".hidden.md", watch / ".git" / "x.md", outside / "d.md"]:
        path.write_text("text", encoding="utf-8")
    (watch / "dirlink").symlink_to(outside)
    (watch / "hidden_target.md").symlink_to(tmp_path / watch / ".hidden.md")
    (watch / "loop.md").symlink_to(tmp_path / watch / "loop.md")

    expected = (tmp_path / "live" / "ok.md").resolve()
    # Pathway may report relative or absolute paths
    assert resolve_watched_file(watch / "ok.md", watch) == expected
    assert resolve_watched_file(tmp_path / "live" / "ok.md", watch) == expected
    for name in [".hidden.md", ".git/x.md", "dirlink/d.md", "hidden_target.md", "loop.md", "missing.md"]:
        assert resolve_watched_file(watch / name, watch) is None, name


@pytest.mark.parametrize(
    "provider, chat, embed",
    [("ollama", "qwen2.5:3b", "nomic-embed-text"), ("openai", "gpt-4o-mini", "text-embedding-3-small")],
)
def test_model_defaults_follow_the_provider(monkeypatch, provider, chat, embed):
    for key in ["PATHWAY_CHAT_MODEL", "PATHWAY_EMBED_MODEL"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PATHWAY_PROVIDER", provider)
    settings = load_settings(env_file=Path(".env.example"))
    assert (settings.chat_model, settings.embed_model) == (chat, embed)
