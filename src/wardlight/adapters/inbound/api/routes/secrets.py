"""`/api/secrets`: masked status of each secret; store or remove a value. Values never come back."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from wardlight.application.secrets import SecretStore
from wardlight.domain.secrets import SecretName, SecretSource, SecretStatus

MAX_SECRET_LENGTH = 4096


class SecretStatusOut(BaseModel):
    """What the UI may show about a secret."""

    name: SecretName
    configured: bool
    source: SecretSource | None
    masked: str | None = Field(description="Mask plus at most the last 4 characters")
    editable: bool = Field(description="False when a read-only source (environment) provides it")


class SecretIn(BaseModel):
    """A new secret value. Validation errors never echo it."""

    value: str = Field(min_length=1, max_length=MAX_SECRET_LENGTH)


def _out(status: SecretStatus) -> SecretStatusOut:
    return SecretStatusOut(
        name=status.name,
        configured=status.configured,
        source=status.source,
        masked=status.masked,
        editable=status.editable,
    )


def build_router(store: SecretStore) -> APIRouter:
    """Router for the secret endpoints (sync: the credential store blocks)."""
    router = APIRouter(prefix="/secrets", tags=["secrets"])

    @router.get("", operation_id="listSecrets")
    def list_secrets() -> list[SecretStatusOut]:
        return [_out(status) for status in store.statuses()]

    @router.put("/{name}", operation_id="setSecret")
    def set_secret(name: SecretName, body: SecretIn) -> SecretStatusOut:
        return _out(store.set(name, body.value))

    @router.delete("/{name}", operation_id="deleteSecret")
    def delete_secret(name: SecretName) -> SecretStatusOut:
        return _out(store.delete(name))

    return router
