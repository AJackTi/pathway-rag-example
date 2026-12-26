from pathlib import Path
import yaml


def test_docker_assets_are_pinned_loopback_and_non_root():
    compose_raw = Path("docker-compose.yml").read_text(encoding="utf-8")
    data = yaml.safe_load(compose_raw)
    services = data.get("services", {})
    assert list(services.keys()) == ["pathway-rag"]
    svc = services["pathway-rag"]
    assert [str(p) for p in svc.get("ports", [])] == ["127.0.0.1:8000:8000"]
    assert "healthcheck" in svc
    assert "0.0.0.0" not in compose_raw

    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    assert "python:3.12-slim" in dockerfile
    assert "pathway==0.35.0" in dockerfile
    assert "USER pathway" in dockerfile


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
