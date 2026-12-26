# `pathway-rag-example` Implementation Plan

**Goal:** Build and publish standalone Project #5 (`pathway-rag-example`) showcasing Pathway `v0.35.0` live incremental streaming RAG with typed REST client, real Pathway streaming server module, live file-watching loopback simulator, CLI, Docker config, Meridian Cloud live docs, bilingual English/Vietnamese READMEs, and full offline tests.

**Spec:** [2026-12-26-pathway-rag-example-design.md](../specs/2026-12-26-pathway-rag-example-design.md)

## Tasks
1. Config validation (`config.py`) + safe watched-folder reader (`files.py`) + tests (`tests/test_config_and_files.py`).
2. Hardened `Dockerfile` + `docker-compose.yml` (`127.0.0.1:8000:8000`, non-root `USER pathway`, pinned `python:3.12-slim` + `pathway==0.35.0`) + 4 Meridian Cloud docs (`data/live_docs/*.md`) + tests (`tests/test_assets_and_compose.py`).
3. Typed Pathway v0.35.0 REST client (`client.py`) + real Pathway streaming server launcher (`pathway_server.py`) + tests (`tests/test_client.py`).
4. Real filesystem-watching loopback `LiveMockPathwayServer` (`live_mock_server.py`), CLI (`cli.py`, `__main__.py`), `Makefile`, and end-to-end live create/modify/delete tests (`tests/test_cli_and_live_sync.py`).
5. Bilingual English default `README.md` + Vietnamese `README.vi.md`, full offline verification, independent review, TDD fix pass, and GitHub publish.
