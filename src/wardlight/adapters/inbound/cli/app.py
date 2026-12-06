"""`wardlight` command line. The entry point injects the application factory (composition root)."""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Protocol

import httpx2
import typer
from fastapi import FastAPI
from pydantic import SecretStr

from wardlight import __version__
from wardlight.adapters.inbound.cli import serve as serving
from wardlight.config import Settings

_HEALTH_OK = 200


class ApplicationHandle(Protocol):
    """What the CLI needs from the wired application."""

    @property
    def api(self) -> FastAPI:
        """The HTTP API."""
        ...

    def prepare_runtime(self) -> None:
        """Create directories and configure logging."""
        ...


AppFactory = Callable[[Settings], ApplicationHandle]


def build_cli(
    app_factory: AppFactory,
    settings_factory: Callable[[], Settings] = Settings,
    http_transport: httpx2.BaseTransport | None = None,
) -> typer.Typer:
    """Build the CLI around an application factory (and an HTTP transport, for tests)."""
    cli = typer.Typer(
        name="wardlight",
        help="Wardlight development CLI. Players use the desktop app instead.",
        no_args_is_help=True,
        add_completion=False,
    )

    @cli.command()
    def version() -> None:
        """Print the version."""
        typer.echo(__version__)

    @cli.command()
    def serve(
        *,
        host: Annotated[
            str | None, typer.Option(help="Bind address (default from settings).")
        ] = None,
        port: Annotated[int | None, typer.Option(help="Port; 0 picks a free one.")] = None,
        token_stdin: Annotated[
            bool, typer.Option(help="Read the API token from the first line of stdin.")
        ] = False,
    ) -> None:
        """Run the backend (HTTP API, background tasks, web app if built)."""
        settings = settings_factory()
        update: dict[str, object] = {}
        if token_stdin:
            try:
                update["api_token"] = SecretStr(serving.read_token(sys.stdin))
            except serving.TokenError as exc:
                raise typer.BadParameter(str(exc), param_hint="--token-stdin") from exc
        settings = settings.model_copy(update=update)
        bind_host = host or settings.host
        sock = serving.bind_socket(bind_host, settings.port if port is None else port)
        actual_port = int(sock.getsockname()[1])
        settings = settings.model_copy(update={"port": actual_port})
        application = app_factory(settings)
        application.prepare_runtime()
        server = serving.make_server(
            application.api, on_ready=lambda: serving.announce(actual_port, sys.stdout)
        )
        server.run(sockets=[sock])

    @cli.command()
    def healthcheck(
        *,
        url: Annotated[str | None, typer.Option(help="Health URL (default: local server).")] = None,
        timeout: Annotated[float, typer.Option(help="Seconds to wait.")] = 3.0,
    ) -> None:
        """Exit 0 when the local server answers its health check (used by Docker)."""
        settings = settings_factory()
        target = url or f"http://127.0.0.1:{settings.port}/api/health"
        headers = {}
        if settings.api_token is not None:
            headers["Authorization"] = f"Bearer {settings.api_token.get_secret_value()}"
        try:
            with httpx2.Client(transport=http_transport, timeout=timeout) as client:
                response = client.get(target, headers=headers)
        except httpx2.HTTPError as exc:
            typer.echo(f"unhealthy: {type(exc).__name__}", err=True)
            raise typer.Exit(1) from exc
        if response.status_code != _HEALTH_OK:
            typer.echo(f"unhealthy: HTTP {response.status_code}", err=True)
            raise typer.Exit(1)
        typer.echo("healthy")

    @cli.command()
    def openapi(
        output: Annotated[Path, typer.Argument(help="Where to write the OpenAPI JSON.")],
    ) -> None:
        """Write the OpenAPI schema (used to generate the frontend API types)."""
        schema = app_factory(settings_factory()).api.openapi()
        output.parent.mkdir(parents=True, exist_ok=True)
        # Same bytes as JSON.stringify(schema, null, 2): release-please rewrites `info.version` in
        # this file on the release PR, and CI checks it is unchanged when regenerated.
        text = json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False)
        output.write_text(text + "\n", encoding="utf-8")
        typer.echo(f"wrote {output}")

    return cli
