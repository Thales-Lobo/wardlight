"""Ollama server: which models are installed (`GET /api/tags`). Generation arrives with M3."""

from typing import Final

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from wardlight.domain.errors import InvalidPayloadError, SourceUnavailableError

SOURCE: Final = "Ollama"
TIMEOUT: Final = httpx2.Timeout(3.0, connect=1.0)
_MAX_MODELS = 500


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)
    name: str = Field(max_length=200)


class _Tags(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)
    models: list[_Model] = Field(default_factory=list, max_length=_MAX_MODELS)


class OllamaServer:
    """`LocalModels` over an Ollama server (local or on the LAN; never through a proxy)."""

    def __init__(
        self, base_url: str, *, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.base_url = base_url
        self._http = httpx2.AsyncClient(
            base_url=base_url, transport=transport, timeout=TIMEOUT, trust_env=False
        )

    async def installed(self) -> list[str]:
        """Names of the installed models."""
        try:
            response = await self._http.get("/api/tags")
        except httpx2.TimeoutException:
            raise SourceUnavailableError(SOURCE, f"no answer from {self.base_url}") from None
        except httpx2.HTTPError:
            raise SourceUnavailableError(SOURCE, f"cannot reach {self.base_url}") from None
        if not response.is_success:
            raise SourceUnavailableError(SOURCE, f"HTTP {response.status_code}")
        try:
            tags = _Tags.model_validate_json(response.content)
        except ValidationError:
            raise InvalidPayloadError(SOURCE, "the model list is not what Ollama sends") from None
        return sorted(model.name for model in tags.models)

    async def aclose(self) -> None:
        """Close the connection pool."""
        await self._http.aclose()
