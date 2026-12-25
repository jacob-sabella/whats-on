import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from test_whatson import HOUR, wait_for, xmltv

from whatson.app import create_app
from whatson.config import Config
from whatson.gate import Gate

TOKEN = "t" * 32
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-06-18",
}


def rpc(client, method, headers=HEADERS, **params):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    return client.post("/mcp", json=body, headers=headers)


def call(client, tool, **arguments):
    result = rpc(client, "tools/call", name=tool, arguments=arguments).json()["result"]
    assert not result.get("isError"), result
    found = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    return found["result"] if set(found) == {"result"} else found


@pytest.fixture
def client(tmp_path):
    now = time.time()
    guide = httpx.MockTransport(
        lambda _: httpx.Response(200, text=xmltv("Cheers", now - 60, now + HOUR))
    )
    config = Config("http://tv/epg", data_dir=tmp_path, mcp_token=TOKEN)
    with TestClient(create_app(config, guide)) as client:
        wait_for(client, lambda s: s["ready"])
        yield client


def test_needs_a_valid_token(client):
    for value in (None, "Bearer wrong", "Bearer ", TOKEN):
        headers = {k: v for k, v in HEADERS.items() if k != "Authorization"}
        if value:
            headers["Authorization"] = value
        assert rpc(client, "tools/list", headers).status_code == 401
    assert rpc(client, "tools/list").status_code == 200


def test_is_off_without_a_credential(tmp_path):
    transport = httpx.MockTransport(lambda _: httpx.Response(502))
    with TestClient(create_app(Config("http://tv", data_dir=tmp_path), transport)) as client:
        assert rpc(client, "tools/list").status_code in (404, 405)


def test_like_then_see_it_then_clear_it(client):
    tools = {tool["name"] for tool in rpc(client, "tools/list").json()["result"]["tools"]}
    assert tools == {
        "whats_on",
        "search_guide",
        "list_likes",
        "change_likes",
        "list_choices",
        "get_stream",
        "refresh_guide",
    }
    assert call(client, "search_guide", query="cheers")["total"] == 1
    assert call(client, "whats_on")["on_now"] == []

    def change(value, action, kind="title", **extra):
        item = {"kind": kind, "value": value, "action": action, **extra}
        return call(client, "change_likes", changes=[item])[0]

    assert change("cheers", "like")["value"] == "Cheers"
    assert call(client, "whats_on")["on_now"][0]["title"] == "Cheers"
    typo = change("Chers", "like")
    assert (typo["result"], typo["similar"]) == ("not found", ["Cheers"])
    assert change("Not on yet", "like", save_anyway=True)["result"] == "liked"
    assert change("golf", "hide", kind="keyword")["result"] == "hidden"
    assert len(client.get("/api/flags").json()) == 3
    assert change("CHEERS", "clear")["result"] == "cleared"
    assert change("Cheers", "clear")["result"] == "not found"
    assert len(call(client, "list_likes")) == 2
    assert call(client, "list_choices", kind="channel")["values"] == ["Fun"]
    assert call(client, "get_stream", channel="fun")["channel"] == "Fun"
    assert call(client, "refresh_guide")["guide_ready"]


async def allows(gate, claims, key):
    token = jwt.encode(claims, key, algorithm="RS256")
    return await gate.allows({"cf-access-jwt-assertion": token})


def test_cloudflare_access_login(tmp_path):
    import asyncio

    key, other = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in "ab")
    config = Config("http://tv", mcp_access_team="me.example.com", mcp_access_aud="app")
    gate = Gate(None, config)

    class Keys:
        def get_signing_key_from_jwt(self, _):
            return type("Key", (), {"key": key.public_key()})

    gate.keys = Keys()
    now = int(time.time())
    good = {"iss": "https://me.example.com", "aud": ["app"], "iat": now, "exp": now + 60}
    assert asyncio.run(allows(gate, good, key))
    assert not asyncio.run(allows(gate, good, other))
    for bad in ({"aud": ["else"]}, {"iss": "https://evil"}, {"exp": now - 60}):
        assert not asyncio.run(allows(gate, good | bad, key))


def test_config_rejects_weak_or_partial_settings():
    base = {"WHATSON_XMLTV_URL": "http://tv"}
    assert not Config.from_env(base).mcp_enabled
    for extra in ({"WHATSON_MCP_TOKEN": "short"}, {"WHATSON_MCP_ACCESS_TEAM": "x"}):
        with pytest.raises(ValueError):
            Config.from_env(base | extra)
