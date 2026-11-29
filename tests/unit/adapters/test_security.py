import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from wardlight.adapters.inbound.api.security import (
    SecurityMiddleware,
    SecurityPolicy,
    bearer_token,
    host_name,
)

TOKEN = "t" * 43
LOCAL = frozenset({"127.0.0.1", "localhost", "::1"})
ORIGINS = frozenset({"http://127.0.0.1:8765"})


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("127.0.0.1:8765", "127.0.0.1"),
        ("LOCALHOST", "localhost"),
        ("[::1]:8765", "::1"),
        ("[::1]", "::1"),
        ("::1", "::1"),
        ("", ""),
    ],
)
def test_host_name(header: str, expected: str) -> None:
    assert host_name(header) == expected


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Bearer abc", "abc"),
        ("bearer  abc ", "abc"),
        ("Basic abc", None),
        ("Bearer ", None),
        ("", None),
    ],
)
def test_bearer_token(header: str, expected: str | None) -> None:
    assert bearer_token(header) == expected


def check(policy: SecurityPolicy, method: str = "GET", path: str = "/api/health", **headers: str):
    base = {"host": "127.0.0.1:8765"}
    return policy.check(method=method, path=path, headers=base | headers)


def test_unknown_host_is_rejected_to_block_dns_rebinding() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS)
    rejection = policy.check(
        method="GET", path="/api/health", headers={"host": "evil.example:8765"}
    )
    assert rejection is not None
    assert rejection.status == 400


def test_empty_allow_list_accepts_any_host() -> None:
    policy = SecurityPolicy(allowed_hosts=frozenset(), allowed_origins=ORIGINS)
    assert policy.check(method="GET", path="/", headers={"host": "wardlight.lan"}) is None


def test_token_required_on_api_paths_only() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS, token=TOKEN)
    missing = check(policy)
    assert missing is not None
    assert missing.status == 401
    wrong = check(policy, authorization="Bearer nope")
    assert wrong is not None
    assert wrong.status == 401
    assert check(policy, authorization=f"Bearer {TOKEN}") is None
    assert check(policy, path="/") is None
    assert check(policy, path="/apix") is None
    metrics = check(policy, path="/metrics")
    assert metrics is not None
    assert metrics.status == 401


def test_preflight_is_left_to_cors() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS, token=TOKEN)
    assert check(policy, method="OPTIONS") is None


def test_cross_origin_writes_are_rejected() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS)
    rejected = check(policy, method="POST", path="/api/x", origin="https://evil.example")
    assert rejected is not None
    assert rejected.status == 403
    assert check(policy, method="POST", path="/api/x", origin="http://127.0.0.1:8765") is None
    assert check(policy, method="POST", path="/api/x") is None  # non-browser clients
    assert check(policy, method="GET", path="/api/x", origin="https://evil.example") is None


def test_middleware_answers_rejections_and_forwards_the_rest() -> None:
    inner = FastAPI()

    @inner.get("/api/ping")
    def ping() -> dict[str, str]:
        return {"pong": "yes"}

    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS, token=TOKEN)
    client = TestClient(SecurityMiddleware(inner, policy), base_url="http://127.0.0.1:8765")
    unauthorized = client.get("/api/ping")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["www-authenticate"] == "Bearer"
    ok = client.get("/api/ping", headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok.json() == {"pong": "yes"}
