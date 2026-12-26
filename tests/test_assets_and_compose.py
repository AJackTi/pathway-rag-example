from pathlib import Path
import yaml


def test_docker_assets_are_pinned_loopback_and_non_root():
    compose_raw = Path("docker-compose.yml").read_text(encoding="utf-8")
    data = yaml.safe_load(compose_raw)
    services = data.get("services", {})
    assert list(services.keys()) == ["pathway-rag"]
    svc = services["pathway-rag"]
    assert [str(p) for p in svc.get("ports", [])] == ["127.0.0.1:8000:8000"]
    hc = svc.get("healthcheck", {})
    hc_cmd = " ".join(str(x) for x in (hc.get("test") or []))
    assert "-X POST" in hc_cmd and "/v1/statistics" in hc_cmd
    assert "0.0.0.0" not in compose_raw

    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "python:3.12-slim" in dockerfile
    assert "pathway[xpack-llm]==0.35.0" in dockerfile
    assert "USER pathway" in dockerfile

    pyproject = Path("pyproject.toml").read_text(encoding="utf-8")
    assert "pathway[xpack-llm]==0.35.0" in pyproject

    pathway_srv = Path("src/pathway_rag/pathway_server.py").read_text(encoding="utf-8")
    assert "LiteLLMEmbedder" in pathway_srv
    assert "OpenAIEmbedder(\n            model=settings.embed_model,\n            base_url=" not in pathway_srv


def test_meridian_cloud_live_docs_exist():
    expected = {
        "pricing_alerts.md": "ALERT-FIN-01",
        "region_status.md": "FAILOVER-AP1",
        "compliance_rules.md": "SOC2-LIVE",
        "incident_feed.md": "INC-701",
    }
    for name, marker in expected.items():
        path = Path("data/live_docs") / name
        assert path.is_file()
        text = path.read_text(encoding="utf-8")
        assert marker in text and len(text) > 200
