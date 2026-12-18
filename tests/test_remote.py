import pytest
from starlette.testclient import TestClient

from mc_compact import account
from mc_compact.remote import make_app

HOST = "mc-example.test.ts.net"
KEY = "a" * 64
HEADERS = {"Authorization": f"Bearer {KEY}", "Accept": "application/json, text/event-stream"}


@pytest.fixture
def client():
    with TestClient(make_app(HOST, KEY), base_url=f"https://{HOST}") as c:
        yield c


def rpc(client, method="tools/list", params=None, **headers):
    return client.post(
        "/mcp",
        headers={**HEADERS, **headers},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )


def test_discovery(client):
    init = rpc(
        client,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "example", "version": "1"},
        },
    )
    assert init.json()["result"]["serverInfo"]["name"] == "Monsieur Cuisine Compact"
    tools = rpc(client).json()["result"]["tools"]
    assert {t["name"] for t in tools} == {"create_recipe", "publish_private"}
    assert rpc(client, host="127.0.0.1:8000").status_code == 200


def test_private_publish(client, monkeypatch):
    calls = []

    def publish(recipe_id, locale):
        calls.append((recipe_id, locale))
        return {"id": recipe_id, "status": "private-publish"}

    monkeypatch.setattr(account, "publish_private", publish)
    args = {"name": "publish_private", "arguments": {"recipe_id": 12, "confirmed": True}}
    assert rpc(client, "tools/call", args, Authorization="Bearer invalid").status_code == 401
    assert not calls
    assert rpc(client, "tools/call", args).json()["result"]["structuredContent"]["id"] == 12
    assert calls == [(12, "en-US")]


def test_gate(client):
    for method in ["GET", "POST", "DELETE", "OPTIONS"]:
        assert client.request(method, "/mcp").status_code == 401
    assert client.get("/mcp?key=" + KEY).status_code == 401
    assert client.get("/mcp", headers=[("Authorization", f"Bearer {KEY}")] * 2).status_code == 401
    assert client.get("/other", headers=HEADERS).status_code == 404
    assert rpc(client, host="evil.example").status_code == 421
    assert rpc(client, origin="https://evil.example").status_code == 403
    assert client.post("/mcp", headers=HEADERS, json={"x": "a" * 262144}).status_code == 413


def test_rate_limit(client):
    for _ in range(60):
        assert rpc(client).status_code == 200
    assert rpc(client).status_code == 429


@pytest.mark.parametrize("host,key", [(HOST, ""), (HOST, "abc"), ("*", KEY), ("localhost", KEY)])
def test_bad_configuration(host, key):
    with pytest.raises(ValueError):
        make_app(host, key)


def test_create_greek_draft(client, monkeypatch):
    def create(recipe):
        payload = recipe.payload()
        assert payload["languageLocale"] == "en-US"
        assert payload["status"] == "draft"
        return {"id": 123, "title": recipe.title, "status": "draft"}

    monkeypatch.setattr(account, "create", create)
    recipe = {
        "title": "Δοκιμή",
        "servings": 2,
        "preparation_minutes": 1,
        "total_minutes": 2,
        "ingredients": [{"name": "Γιαούρτι", "amount": "150", "unit": "g"}],
        "steps": [{"instruction": "Ζύγισε το γιαούρτι.", "settings": {"weight_g": 150}}],
    }
    args = {"name": "create_recipe", "arguments": {"recipe": recipe}}
    assert (
        rpc(client, "tools/call", args).json()["result"]["structuredContent"]["title"] == "Δοκιμή"
    )
