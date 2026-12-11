import json

import httpx
import pytest

from config.settings import get_settings
from integration.factsales import build_payload, publish_hunt_run


@pytest.fixture(autouse=True)
def _clear_settings_cache(monkeypatch):
    for name in (
        "FACTSALES_HUNT_WEBHOOK_URL",
        "FACTSALES_HUNT_INTERNAL_TOKEN",
        "FACTSALES_TENANT_ID",
        "FACTSALES_HUNT_SOURCE_SCOPE",
    ):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_build_payload_maps_engine_lead_to_factales_contract():
    payload = build_payload(
        "hunt-1",
        [{
            "company_name": " Example Factory ",
            "website": "https://Example.Factory/about",
            "country_code": "CN",
            "description": "A supplier",
            "source_keyword": "factory distributor",
            "emails": ["buyer@example.factory"],
            "decision_makers": [{
                "name": "Jane Doe",
                "title": "Owner",
                "email": "jane@example.factory",
                "linkedin": "https://linkedin.com/in/jane",
            }],
            "evidence": [
                {"claim": "product page", "source_url": "https://example.factory/product"},
                {"claim": "missing url"},
            ],
            "customs_data": "2025 shipments",
        }],
        tenant_id="11111111-1111-4111-8111-111111111111",
        source_scope="ai-hunter",
    )

    assert payload["tenant_id"] == "11111111-1111-4111-8111-111111111111"
    assert payload["source_scope"] == "ai-hunter"
    assert payload["idempotency_key"].startswith("hunt:")
    record = payload["records"][0]
    assert record["company_name"] == "Example Factory"
    assert record["company_domain"] == "example.factory"
    assert record["company_country"] == "CN"
    assert record["person_email"] == "jane@example.factory"
    assert record["profile_text"] == "A supplier"
    assert record["evidence"] == [{
        "source_url": "https://example.factory/product",
        "evidence_type": "import_signal",
        "claim": "product page",
        "confidence": "medium",
    }]


@pytest.mark.asyncio
async def test_publish_marks_response_and_failure(monkeypatch):
    monkeypatch.setenv("FACTSALES_HUNT_WEBHOOK_URL", "https://factsales.invalid/webhook")
    monkeypatch.setenv("FACTSALES_HUNT_INTERNAL_TOKEN", "test-token")
    monkeypatch.setenv("FACTSALES_TENANT_ID", "11111111-1111-4111-8111-111111111111")

    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Internal-Token"] == "test-token"
        assert json.loads(request.content)["records"][0]["company_name"] == "Example Factory"
        return httpx.Response(201, json={"success": True, "data": {"run_id": "run-1"}})

    transport = httpx.MockTransport(ok_handler)
    hunt = {"result": {"leads": [{"company_name": "Example Factory", "website": "https://example.factory"}]}}
    assert await publish_hunt_run("hunt-1", hunt, transport=transport) == "published"
    assert hunt["factsales_push_status"] == "published"

    def fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    hunt = {"result": {"leads": []}}
    assert await publish_hunt_run(
        "hunt-2", hunt, transport=httpx.MockTransport(fail_handler)
    ) == "failed"
    assert hunt["factsales_push_status"] == "failed"
    assert "503" in hunt["factsales_push_error"]


@pytest.mark.asyncio
async def test_publish_skips_when_unconfigured(monkeypatch):
    monkeypatch.delenv("FACTSALES_HUNT_WEBHOOK_URL", raising=False)
    hunt = {}
    assert await publish_hunt_run("hunt-3", hunt) == "skipped"
    assert hunt["factsales_push_status"] == "skipped"
