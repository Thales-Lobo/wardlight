import stat
from collections.abc import Callable
from pathlib import Path

import keyring.errors
import pytest
from keyring.backend import KeyringBackend

from wardlight.adapters.outbound.secrets.credential_manager import CredentialManagerSecrets
from wardlight.adapters.outbound.secrets.file_store import FileSecrets
from wardlight.adapters.outbound.secrets.readonly import DockerSecrets, EnvironmentSecrets
from wardlight.domain.secrets import SecretName, SecretStoreUnavailableError

RIOT = SecretName.RIOT_API_KEY
KEY = "RGAPI-00000000-0000-0000-0000-000000000000"


def test_environment_variable_then_file(tmp_path: Path) -> None:
    assert EnvironmentSecrets({"WARDLIGHT_RIOT_API_KEY": f" {KEY} "}).get(RIOT) == KEY
    secret_file = tmp_path / "riot"
    secret_file.write_text(KEY + "\n")
    environment = EnvironmentSecrets({"WARDLIGHT_RIOT_API_KEY_FILE": str(secret_file)})
    assert environment.get(RIOT) == KEY
    assert EnvironmentSecrets({}).get(RIOT) is None


def test_environment_file_that_cannot_be_read(tmp_path: Path) -> None:
    environment = EnvironmentSecrets({"WARDLIGHT_RIOT_API_KEY_FILE": str(tmp_path / "missing")})
    with pytest.raises(SecretStoreUnavailableError):
        environment.get(RIOT)


def test_read_only_sources_refuse_writes(tmp_path: Path) -> None:
    for backend in (EnvironmentSecrets({}), DockerSecrets(tmp_path)):
        assert not backend.writable
        with pytest.raises(SecretStoreUnavailableError):
            backend.set(RIOT, KEY)
        with pytest.raises(SecretStoreUnavailableError):
            backend.delete(RIOT)


def test_docker_secrets(tmp_path: Path) -> None:
    (tmp_path / "wardlight_riot_api_key").write_text(KEY)
    assert DockerSecrets(tmp_path).get(RIOT) == KEY
    assert DockerSecrets(tmp_path).get(SecretName.OPENAI_API_KEY) is None


def test_file_store_round_trip_with_owner_only_permissions(tmp_path: Path) -> None:
    path = tmp_path / "data" / "store.json"
    store = FileSecrets(path)
    assert store.get(RIOT) is None
    store.set(RIOT, KEY)
    assert store.get(RIOT) == KEY
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    store.delete(RIOT)
    store.delete(RIOT)
    assert store.get(RIOT) is None


@pytest.mark.parametrize("content", ["not json", "[1, 2]", '{"riot_api_key": 5}'])
def test_corrupt_file_is_reported_without_content(tmp_path: Path, content: str) -> None:
    path = tmp_path / "store.json"
    path.write_text(content)
    with pytest.raises(SecretStoreUnavailableError) as error:
        FileSecrets(path).get(RIOT)
    assert content not in str(error.value)


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        self.values: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.values.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.values[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.values:
            raise keyring.errors.PasswordDeleteError(username)
        del self.values[(service, username)]


class BrokenKeyring(MemoryKeyring):
    def get_password(self, service: str, username: str) -> str | None:
        raise keyring.errors.KeyringLocked

    def set_password(self, service: str, username: str, password: str) -> None:
        raise keyring.errors.PasswordSetError

    def delete_password(self, service: str, username: str) -> None:
        raise keyring.errors.KeyringLocked


def test_credential_manager_round_trip() -> None:
    backend = MemoryKeyring()
    store = CredentialManagerSecrets(backend, service="test.service")
    store.set(RIOT, KEY)
    assert backend.values == {("test.service", "riot_api_key"): KEY}
    assert store.get(RIOT) == KEY
    store.delete(RIOT)
    store.delete(RIOT)
    assert store.get(RIOT) is None


def test_credential_manager_errors_become_domain_errors() -> None:
    store = CredentialManagerSecrets(BrokenKeyring())
    calls: list[Callable[[], object]] = [
        lambda: store.get(RIOT),
        lambda: store.set(RIOT, KEY),
        lambda: store.delete(RIOT),
    ]
    for call in calls:
        with pytest.raises(SecretStoreUnavailableError):
            call()
