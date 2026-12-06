import pytest

from wardlight.application.secrets import SecretStore
from wardlight.domain.secrets import (
    InvalidSecretError,
    SecretName,
    SecretSource,
    SecretStoreUnavailableError,
)

RIOT_KEY = "RGAPI-00000000-0000-0000-0000-000000000000"
OTHER_KEY = RIOT_KEY[:-1] + "a"  # built, so it is not a key-shaped literal


class FakeBackend:
    def __init__(self, source: SecretSource, *, writable: bool, values: dict[str, str]) -> None:
        self.source = source
        self.writable = writable
        self.values = values

    def get(self, name: SecretName) -> str | None:
        return self.values.get(name.value)

    def set(self, name: SecretName, value: str) -> None:
        self.values[name.value] = value

    def delete(self, name: SecretName) -> None:
        self.values.pop(name.value, None)


def make(
    env: dict[str, str] | None = None, stored: dict[str, str] | None = None
) -> tuple[SecretStore, FakeBackend, list[str]]:
    seen: list[str] = []
    environment = FakeBackend(SecretSource.ENVIRONMENT, writable=False, values=env or {})
    file = FakeBackend(SecretSource.FILE, writable=True, values=stored or {})
    return SecretStore([environment, file], on_secret_seen=seen.append), file, seen


def test_environment_wins_and_is_not_editable() -> None:
    store, _, seen = make(env={"riot_api_key": RIOT_KEY}, stored={"riot_api_key": OTHER_KEY})
    assert store.get(SecretName.RIOT_API_KEY) == RIOT_KEY
    status = store.status(SecretName.RIOT_API_KEY)
    assert status.source is SecretSource.ENVIRONMENT
    assert not status.editable
    assert seen == [RIOT_KEY, RIOT_KEY]


def test_set_validates_stores_and_reports_masked_status() -> None:
    store, file, seen = make()
    status = store.set(SecretName.RIOT_API_KEY, f" {RIOT_KEY} ")
    assert file.values == {"riot_api_key": RIOT_KEY}
    assert status.configured
    assert status.source is SecretSource.FILE
    assert status.editable
    assert status.masked is not None
    assert RIOT_KEY not in status.masked
    assert RIOT_KEY in seen


def test_invalid_values_are_not_stored() -> None:
    store, file, _ = make()
    with pytest.raises(InvalidSecretError):
        store.set(SecretName.RIOT_API_KEY, "not-a-key")
    assert file.values == {}


def test_delete_falls_back_to_lower_sources() -> None:
    store, file, _ = make(stored={"riot_api_key": RIOT_KEY})
    status = store.delete(SecretName.RIOT_API_KEY)
    assert not status.configured
    assert status.editable
    assert file.values == {}


def test_statuses_cover_every_secret() -> None:
    store, _, _ = make()
    assert {status.name for status in store.statuses()} == set(SecretName)


def test_without_a_writable_backend_writes_fail() -> None:
    env = FakeBackend(SecretSource.ENVIRONMENT, writable=False, values={})
    store = SecretStore([env], on_secret_seen=lambda _: None)
    assert not store.status(SecretName.RIOT_API_KEY).editable
    with pytest.raises(SecretStoreUnavailableError):
        store.set(SecretName.RIOT_API_KEY, RIOT_KEY)


def test_only_one_writable_backend() -> None:
    a = FakeBackend(SecretSource.FILE, writable=True, values={})
    b = FakeBackend(SecretSource.CREDENTIAL_MANAGER, writable=True, values={})
    with pytest.raises(ValueError, match="at most one"):
        SecretStore([a, b], on_secret_seen=lambda _: None)


def test_a_fingerprint_tells_keys_apart_without_revealing_them() -> None:
    store, _, _ = make(stored={"riot_api_key": RIOT_KEY})
    first = store.fingerprint(SecretName.RIOT_API_KEY)
    assert first is not None
    assert RIOT_KEY not in first
    assert store.fingerprint(SecretName.RIOT_API_KEY) == first
    store.set(SecretName.RIOT_API_KEY, OTHER_KEY)
    assert store.fingerprint(SecretName.RIOT_API_KEY) not in {None, first}
    assert store.fingerprint(SecretName.OPENAI_API_KEY) is None
