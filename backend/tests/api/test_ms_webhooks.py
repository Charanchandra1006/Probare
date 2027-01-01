import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from test_graph_inbox import graph_delivery, security_data

@pytest.mark.asyncio
async def test_webhook_validation_token():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/api/v1/integrations/microsoft/webhooks?validationToken=test-token-123")
    
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.text == "test-token-123"

@pytest.mark.asyncio
async def test_webhook_post_valid_payload(graph_delivery):
    # A valid delivery requires an operator-bound subscription and resource.
    payload = {"value": [graph_delivery[2]]}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.post("/api/v1/integrations/microsoft/webhooks", json=payload)
    
    assert response.status_code == 202

@pytest.mark.asyncio
async def test_webhook_post_invalid_json():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.post("/api/v1/integrations/microsoft/webhooks", content="invalid json")
    
    assert response.status_code == 400
