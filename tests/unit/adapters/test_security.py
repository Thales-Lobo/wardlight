import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from wardlight.adapters.inbound.api.security import (
    SECURITY_HEADERS,
    FailureLimiter,
    SecurityMiddleware,
    SecurityPolicy,
    bearer_token,
    host_name,
    normalized_path,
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
        ("", None),
        ("127.0.0.1:abc", None),
        ("127.0.0.1:8765@evil.example", None),
        ("evil.example/127.0.0.1", None),
        ("127.0.0.1 :8765", None),
    ],
)
def test_host_name(header: str, expected: str | None) -> None:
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
    foreign_read = check(policy, method="GET", path="/api/x", origin="https://evil.example")
    assert foreign_read is not None  # cross-site reads of the API are refused too
    assert check(policy, method="GET", path="/", origin="https://evil.example") is None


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


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api/health", "/api/health"),
        ("//api/health", "/api/health"),
        ("/API/Health", "/api/health"),
        ("/./api/./health", "/api/health"),
        ("/static/../api/health", "/api/health"),
        ("/../../api", "/api"),
        ("\\api\\health", "/api/health"),
        ("/", "/"),
    ],
)
def test_normalized_path(path: str, expected: str) -> None:
    assert normalized_path(path) == expected


@pytest.mark.parametrize(
    "path", ["//api/health", "/API/health", "/api//health", "/./api/health", "/x/../api/health"]
)
def test_token_check_covers_path_variants(path: str) -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS, token=TOKEN)
    rejection = check(policy, path=path)
    assert rejection is not None
    assert rejection.status == 401


def test_cross_site_requests_to_the_api_are_rejected() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS)
    foreign = check(policy, path="/api/x", origin="https://evil.example")
    assert foreign is not None
    assert foreign.status == 403
    no_cors = check(policy, path="/api/x", **{"sec-fetch-site": "cross-site"})
    assert no_cors is not None
    assert no_cors.status == 403
    assert check(policy, path="/api/x", **{"sec-fetch-site": "same-origin"}) is None
    trusted = {"origin": "http://127.0.0.1:8765", "sec-fetch-site": "cross-site"}
    assert check(policy, path="/api/x", **trusted) is None
    assert check(policy, path="/", **{"sec-fetch-site": "cross-site"}) is None  # web app files


def test_null_origin_cannot_write() -> None:
    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS)
    rejection = check(policy, method="POST", path="/api/x", origin="null")
    assert rejection is not None
    assert rejection.status == 403


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limiter_blocks_after_repeated_failures_then_recovers() -> None:
    clock = FakeClock()
    limiter = FailureLimiter(max_failures=3, window_seconds=60, clock=clock)
    for _ in range(3):
        assert limiter.retry_after("10.0.0.2") is None
        limiter.record_failure("10.0.0.2")
    wait = limiter.retry_after("10.0.0.2")
    assert wait is not None
    assert 1 <= wait <= 61
    assert limiter.retry_after("10.0.0.3") is None
    clock.now += 61
    assert limiter.retry_after("10.0.0.2") is None


def test_limiter_tracks_a_bounded_number_of_clients() -> None:
    limiter = FailureLimiter(max_failures=1, max_clients=2, clock=FakeClock())
    for client in ("a", "b", "c"):
        limiter.record_failure(client)
    assert limiter.retry_after("a") is None  # evicted
    assert limiter.retry_after("c") is not None


def secured_app(limiter: FailureLimiter | None = None) -> TestClient:
    inner = FastAPI()

    @inner.get("/api/ping")
    def ping() -> dict[str, str]:
        return {"pong": "yes"}

    @inner.get("/page")
    def page() -> dict[str, str]:
        return {"page": "yes"}

    policy = SecurityPolicy(allowed_hosts=LOCAL, allowed_origins=ORIGINS, token=TOKEN)
    app = SecurityMiddleware(inner, policy, limiter)
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_repeated_bad_tokens_get_429_even_with_the_right_token() -> None:
    client = secured_app(FailureLimiter(max_failures=3, clock=FakeClock()))
    for _ in range(3):
        assert client.get("/api/ping", headers={"Authorization": "Bearer nope"}).status_code == 401
    blocked = client.get("/api/ping", headers={"Authorization": f"Bearer {TOKEN}"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert client.get("/page").status_code == 200  # unprotected paths are not limited


def test_security_headers_on_every_response() -> None:
    client = secured_app()
    for response in (
        client.get("/api/ping"),
        client.get("/api/ping", headers={"Authorization": f"Bearer {TOKEN}"}),
        client.get("/page"),
    ):
        for name, value in SECURITY_HEADERS:
            assert response.headers[name] == value
    assert "frame-ancestors 'none'" in client.get("/page").headers["content-security-policy"]
    api = client.get("/api/ping", headers={"Authorization": f"Bearer {TOKEN}"})
    assert api.headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/page").headers
