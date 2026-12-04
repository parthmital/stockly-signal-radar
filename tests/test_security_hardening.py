"""Security regression tests covering SSRF, XSS sinks, XML bombs, secret leaks, and headers."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main as api_main
from app.connectors.base import FetchContext, build_raw_document
from app.connectors.google_news import fetch_google_news_documents
from app.connectors.sec_edgar import fetch_sec_edgar_documents
from app.detection.indirect_detector import (
    LlmUsageStats,
    detect_indirect_signals,
    resolve_llm_provider,
)
from app.export.exporter import sanitize_csv_cell
from app.models import RawDocument
from app.security import sanitize_http_url, scrub_sensitive_text, validate_webhook_url
from app.storage import RadarStorage


def test_webhook_rejects_ssrf_schemes_metadata_and_loopback(tmp_path: Path, monkeypatch) -> None:
    """SEC-01: Webhook endpoint blocks HTTP, cloud metadata IPs, localhost, and private DNS."""
    db_file = tmp_path / "sec_radar.db"
    monkeypatch.setattr(api_main, "RadarStorage", lambda: RadarStorage(db_path=db_file))
    RadarStorage(db_path=db_file)
    client = TestClient(api_main.app)

    for bad_url in (
        "http://169.254.169.254/latest/meta-data/",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1:8000/api/companies",
        "https://localhost/webhook",
        "https://user:pass@hooks.example.com/radar",
        "file:///etc/passwd",
    ):
        resp = client.post("/api/export/webhook", json={"webhook_url": bad_url})
        assert resp.status_code == 400, f"Expected 400 for {bad_url}, got {resp.status_code}"

    # DNS resolution returning loopback must also be rejected
    monkeypatch.setattr(
        "app.security.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(2, 1, 6, "", ("127.0.0.1", 443))],
    )
    with pytest.raises(ValueError, match="restricted network"):
        validate_webhook_url("https://rebind.example.com/hook")

    # Host allowlist enforcement
    monkeypatch.setattr(
        "app.security.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    with pytest.raises(ValueError, match="RADAR_WEBHOOK_ALLOWED_HOSTS"):
        validate_webhook_url(
            "https://hooks.evil.example/ingest",
            allowed_hosts=("hooks.slack.com",),
        )
    assert (
        validate_webhook_url(
            "https://hooks.slack.com/services/T0/B0/X",
            allowed_hosts=("hooks.slack.com",),
        )
        == "https://hooks.slack.com/services/T0/B0/X"
    )


def test_source_url_sanitization_blocks_javascript_and_data_uris() -> None:
    """SEC-02: Non-HTTP(S) URLs from untrusted feeds are stripped at ingestion."""
    assert sanitize_http_url("javascript:alert(document.domain)") == ""
    assert sanitize_http_url("data:text/html,<script>alert(1)</script>") == ""
    assert sanitize_http_url("https://boards.greenhouse.io/saronic/jobs/1").startswith("https://")

    doc = build_raw_document(
        source_name="greenhouse",
        unique_key="bad_1",
        source_type="job_posting",
        company_name="Acme Mfg",
        company_domain="acme.example",
        title="Materials Planner",
        body_text="Daily shortage spreadsheets slow assembly.",
        source_url="javascript:alert(1)",
    )
    assert doc.source_url == ""


@pytest.mark.anyio
async def test_google_news_blocks_xml_entity_expansion_bomb(tmp_path: Path) -> None:
    """SEC-03: Malicious XML DOCTYPE entity payloads are rejected safely by defusedxml."""
    bomb_xml = """<?xml version="1.0"?>
    <!DOCTYPE lolz [
      <!ENTITY lol "lol">
      <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
    ]>
    <rss><channel><item><title>&lol2;</title><link>https://example.com</link></item></channel></rss>
    """

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=bomb_xml)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ctx = FetchContext(client=client, cache_dir=tmp_path, use_cache=False)
        docs = await fetch_google_news_documents(
            ctx,
            {"queries": ["manufacturing shortage"], "max_items_per_query": 5},
        )
    assert docs == []


@pytest.mark.anyio
async def test_gemini_uses_header_auth_and_scrubs_secrets(monkeypatch) -> None:
    """SEC-04: Gemini key is passed via x-goog-api-key header, never in URL query strings."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "matches": [
                                                {
                                                    "signal_id": "manual_daily_shortage_reports",
                                                    "match_type": "indirect",
                                                    "evidence_quote": (
                                                        "Planners reconcile spreadsheets before "
                                                        "every morning shift."
                                                    ),
                                                    "confidence": 0.85,
                                                    "reason": "Manual spreadsheet tracking.",
                                                }
                                            ]
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 30},
            },
        )

    fake_settings = SimpleNamespace(
        radar_llm_provider="gemini",
        radar_llm_model="gemini-2.0-flash",
        openai_api_key="",
        gemini_api_key="AIzaFakeTestKeyForHeaderCheckOnly12345",
        anthropic_api_key="",
        deepseek_api_key="",
        ollama_base_url="http://127.0.0.1:11434",
    )
    monkeypatch.setattr("app.detection.indirect_detector.get_settings", lambda: fake_settings)

    doc = RawDocument(
        doc_id="doc_gem_1",
        source_name="greenhouse",
        source_type="job_posting",
        company_name="Acme Mfg",
        company_domain="acme.example",
        title="Materials Planner",
        body_text=(
            "Manage inventory supply chain MRP scheduling across manufacturing warehouse sites. "
            "Planners reconcile spreadsheets before every morning shift."
        ),
        source_url="https://example.com/job",
        naics_code="332710",
    )
    usage = LlmUsageStats()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        matches = await detect_indirect_signals(
            doc=doc,
            canonical_company="Acme Mfg",
            domain="acme.example",
            exclude_signal_ids=set(),
            usage=usage,
            client=client,
        )

    assert len(captured) == 1
    req = captured[0]
    assert "key=" not in str(req.url)
    assert req.headers.get("x-goog-api-key") == "AIzaFakeTestKeyForHeaderCheckOnly12345"
    assert len(matches) == 1

    redacted = scrub_sensitive_text("GET https://api.example.com?key=secret123 Bearer tok_abc")
    assert "secret123" not in redacted
    assert "tok_abc" not in redacted


@pytest.mark.anyio
async def test_deepseek_flash_auto_resolution_bearer_auth_and_usage(monkeypatch) -> None:
    """DeepSeek provider auto-resolves from DEEPSEEK_API_KEY and calls deepseek-flash."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "model": "deepseek-flash",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "matches": [
                                        {
                                            "signal_id": "manual_daily_shortage_reports",
                                            "match_type": "indirect",
                                            "evidence_quote": (
                                                "Planners reconcile spreadsheets before "
                                                "every morning shift."
                                            ),
                                            "confidence": 0.88,
                                            "reason": "Manual daily spreadsheet reconciliation.",
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 35},
            },
        )

    fake_settings = SimpleNamespace(
        radar_llm_provider="auto",
        radar_llm_model="",
        openai_api_key="",
        gemini_api_key="",
        anthropic_api_key="",
        deepseek_api_key="sk-fake-deepseek-test-key",
        ollama_base_url="http://127.0.0.1:11434",
    )
    assert resolve_llm_provider(fake_settings) == "deepseek"
    monkeypatch.setattr("app.detection.indirect_detector.get_settings", lambda: fake_settings)

    doc = RawDocument(
        doc_id="doc_ds_1",
        source_name="greenhouse",
        source_type="job_posting",
        company_name="Acme Mfg",
        company_domain="acme.example",
        title="Materials Planner",
        body_text=(
            "Manage inventory supply chain MRP scheduling across manufacturing warehouse sites. "
            "Planners reconcile spreadsheets before every morning shift."
        ),
        source_url="https://example.com/job",
        naics_code="332710",
    )
    usage = LlmUsageStats()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        matches = await detect_indirect_signals(
            doc=doc,
            canonical_company="Acme Mfg",
            domain="acme.example",
            exclude_signal_ids=set(),
            usage=usage,
            client=client,
        )

    assert len(captured) == 1
    req = captured[0]
    assert str(req.url) == "https://api.deepseek.com/chat/completions"
    assert req.headers.get("authorization") == "Bearer sk-fake-deepseek-test-key"
    body = json.loads(req.content.decode("utf-8"))
    assert body["model"] == "deepseek-flash"
    assert body["thinking"] == {"type": "disabled"}
    assert body["response_format"] == {"type": "json_object"}
    assert usage.mode == "llm:deepseek"
    assert usage.tokens_input == 120
    assert usage.tokens_output == 35
    assert usage.cost_usd > 0
    assert len(matches) == 1


def test_csv_sanitization_blocks_leading_whitespace_and_newline_formulas() -> None:
    """SEC-05: Leading whitespace or newlines before formula prefixes are neutralized."""
    assert sanitize_csv_cell(" =cmd|'/C calc'!A0").startswith("'")
    assert sanitize_csv_cell('\n=HYPERLINK("http://evil")').startswith("'")
    assert sanitize_csv_cell("\t@SUM(1,1)").startswith("'")


@pytest.mark.anyio
async def test_security_headers_input_bounds_and_path_traversal_guards(
    tmp_path: Path, monkeypatch
) -> None:
    """SEC-06: Security headers, source allowlist, cache traversal, and EDGAR path checks hold."""
    db_file = tmp_path / "sec_headers.db"
    monkeypatch.setattr(api_main, "RadarStorage", lambda: RadarStorage(db_path=db_file))
    client = TestClient(api_main.app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert health.headers["Cache-Control"] == "no-store"
    assert "default-src 'none'" in health.headers["Content-Security-Policy"]

    bad_scan = client.post("/api/scans", json={"sources": ["../../etc/passwd"]})
    assert bad_scan.status_code == 422

    async with httpx.AsyncClient() as http:
        ctx = FetchContext(client=http, cache_dir=tmp_path, use_cache=False)
        cache_path = ctx._cache_path("../../evil", "https://example.com")
        assert cache_path.resolve().parent.parent == tmp_path.resolve()

    # Malformed EDGAR adsh/filename with path traversal must be ignored
    def sec_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "hits": {
                    "hits": [
                        {
                            "_id": "0001-24-000001:../../secret.txt",
                            "_source": {"sics": ["3721"], "ciks": ["12345"]},
                        }
                    ]
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(sec_handler)) as sec_http:
        sec_ctx = FetchContext(client=sec_http, cache_dir=tmp_path, use_cache=False)
        filings = await fetch_sec_edgar_documents(
            sec_ctx, {"queries": ["inventory"], "max_filings_per_query": 2}
        )
    assert filings == []
