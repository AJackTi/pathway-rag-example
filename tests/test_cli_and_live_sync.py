import shutil
import socket

import httpx
import pytest

from pathway_rag.cli import main
from pathway_rag.client import PathwayClient
from pathway_rag.config import Settings
from pathway_rag.live_mock_server import LiveMockPathwayServer


def test_live_mock_server_syncs_create_modify_delete_in_real_time_with_zero_restart(tmp_path):
    watch_dir = tmp_path / "live_docs"
    shutil.copytree("data/live_docs", watch_dir)

    captured_port = 0
    with LiveMockPathwayServer(watch_dir=watch_dir, poll_interval=0.05) as srv:
        assert srv.host == "127.0.0.1"
        captured_port = srv.port
        with PathwayClient(Settings(base_url=srv.base_url)) as client:
            # 1. Initial 4 docs indexed
            stats0 = client.statistics()
            assert stats0.file_count == 4
            assert client.retrieve("FLASH-999", k=3) == []

            # 2. Drop a new file LIVE -> indexed automatically without restarting server
            flash = watch_dir / "flash_outage.md"
            flash.write_text("# Flash Outage\nCode FLASH-999 status INVESTIGATING in eu-west-1.\n", encoding="utf-8")
            srv.sync_now()
            stats1 = client.statistics()
            assert stats1.file_count == 5
            hits_new = client.retrieve("FLASH-999", k=3)
            assert len(hits_new) == 1 and "INVESTIGATING" in hits_new[0].text

            # 3. Modify the file LIVE -> updated immediately
            flash.write_text("# Flash Outage\nCode FLASH-999 status RESOLVED after DNS failover.\n", encoding="utf-8")
            srv.sync_now()
            ans = client.answer("What is the status of FLASH-999?", return_context_docs=True)
            assert "RESOLVED" in ans.response

            # 4. Glob pattern filtering works
            comp_hits = client.retrieve("SOC2-LIVE", k=3, filepath_globpattern="*compliance*")
            assert len(comp_hits) >= 1 and all("compliance_rules.md" in h.metadata["path"] for h in comp_hits)
            assert client.retrieve("SOC2-LIVE", k=3, filepath_globpattern="*pricing*") == []

            # 5. Delete file LIVE -> evicted cleanly from index
            flash.unlink()
            srv.sync_now()
            assert client.statistics().file_count == 4
            assert client.retrieve("FLASH-999", k=3) == []

    # Port closed after context exit
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", captured_port), timeout=1)


@pytest.mark.filterwarnings("ignore:Skipping")
def test_escaping_symlink_does_not_freeze_the_live_index(tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("OUTSIDE-1", encoding="utf-8")
    watch_dir = tmp_path / "live"
    watch_dir.mkdir()
    (watch_dir / "old.md").write_text("OLD-1", encoding="utf-8")
    with LiveMockPathwayServer(watch_dir=watch_dir, poll_interval=60) as srv:
        with PathwayClient(Settings(base_url=srv.base_url)) as client:
            (watch_dir / "escape.md").symlink_to(outside)
            (watch_dir / "old.md").unlink()
            (watch_dir / "new.md").write_text("NEW-1", encoding="utf-8")
            srv.sync_now()
            assert [d["path"] for d in client.list_documents()] == ["new.md"]


def test_mock_exposes_the_same_routes_and_methods_as_the_real_server(tmp_path):
    with LiveMockPathwayServer(watch_dir=tmp_path) as srv:
        # Status codes observed on pathway==0.35.0 with BaseRAGQuestionAnswerer.build_server
        assert httpx.post(f"{srv.base_url}/v1/inputs", json={}).status_code == 404
        for path in ["/v1/statistics", "/v2/list_documents"]:
            assert httpx.post(f"{srv.base_url}{path}", json={}).status_code == 200
            assert httpx.get(f"{srv.base_url}{path}").status_code == 405


def test_cli_demo_offline_and_subcommands(monkeypatch, tmp_path, capsys):
    for key in ["RAG_ENV_FILE", "PATHWAY_BASE_URL", "PATHWAY_API_KEY", "PATHWAY_WATCH_DIR"]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("RAG_ENV_FILE", str(tmp_path / ".env.missing"))

    assert main(["demo-offline"]) == 0
    out = capsys.readouterr().out
    assert "FLASH-999" in out
    assert "INVESTIGATING" in out
    assert "RESOLVED" in out
    assert "evicted" in out.lower() or "file_count=4" in out

    watch_dir = tmp_path / "docs"
    shutil.copytree("data/live_docs", watch_dir)
    with LiveMockPathwayServer(watch_dir=watch_dir, poll_interval=0.05) as srv:
        monkeypatch.setenv("PATHWAY_BASE_URL", srv.base_url)
        assert main(["stats"]) == 0
        assert "file_count=4" in capsys.readouterr().out
        assert main(["inputs"]) == 0
        assert "pricing_alerts.md" in capsys.readouterr().out
        # Mock server rejects invalid k with HTTP 400 and defaults /v2/answer return_context_docs=False
        bad_k = httpx.post(f"{srv.base_url}/v1/retrieve", json={"query": "INC-701", "k": "abc"})
        assert bad_k.status_code == 400
        bad_k0 = httpx.post(f"{srv.base_url}/v1/retrieve", json={"query": "INC-701", "k": 0})
        assert bad_k0.status_code == 400
        ans_default = httpx.post(f"{srv.base_url}/v2/answer", json={"prompt": "INC-701"}).json()
        assert "context_docs" not in ans_default
        assert main(["retrieve", "INC-701", "--k", "2"]) == 0
        assert "500 GB/hr" in capsys.readouterr().out
        assert main(["ask", "What is ALERT-FIN-01?"]) == 0
        assert "$5,000/day" in capsys.readouterr().out
        assert main(["retrieve", "   "]) != 0
        assert "empty" in capsys.readouterr().err.lower()
