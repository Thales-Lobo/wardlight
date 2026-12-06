"""`wardlight` command line. The entry point injects the application factory (composition root)."""

import asyncio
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
from wardlight.application.doctor import Diagnosis
from wardlight.config import Settings
from wardlight.domain.doctor import CheckStatus
from wardlight.domain.recording import ReplaySpeed

_HEALTH_OK = 200
HostOption = Annotated[str | None, typer.Option(help="Bind address (default from settings).")]
PortOption = Annotated[int | None, typer.Option(help="Port; 0 picks a free one.")]
TokenOption = Annotated[bool, typer.Option(help="Read the API token from the first line of stdin.")]


class ApplicationHandle(Protocol):
    """What the CLI needs from the wired application."""

    @property
    def api(self) -> FastAPI:
        """The HTTP API."""
        ...

    def prepare_runtime(self) -> None:
        """Create directories and configure logging."""
        ...

    async def diagnose(self, *, probe: bool) -> Diagnosis:
        """Run the doctor's checks once (and the live probe)."""
        ...


AppFactory = Callable[[Settings], ApplicationHandle]
Anonymizer = Callable[[Path, Path], int]
"""Writes an anonymized copy of a recording; returns its size (wired by the entry point)."""


def build_cli(
    app_factory: AppFactory,
    settings_factory: Callable[[], Settings] = Settings,
    http_transport: httpx2.BaseTransport | None = None,
    anonymizer: Anonymizer | None = None,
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

    _add_server_commands(cli, app_factory, settings_factory, anonymizer)
    _add_doctor_command(cli, app_factory, settings_factory)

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


def _add_server_commands(
    cli: typer.Typer,
    app_factory: AppFactory,
    settings_factory: Callable[[], Settings],
    anonymizer: Anonymizer | None,
) -> None:
    """`serve`, `record`, `replay` and `anonymize`: the backend in its run modes."""

    def run_server(
        update: dict[str, object], host: str | None, port: int | None, *, token_stdin: bool
    ) -> None:
        settings = settings_factory()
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
    def serve(
        *,
        host: HostOption = None,
        port: PortOption = None,
        token_stdin: TokenOption = False,
    ) -> None:
        """Run the backend (HTTP API, background tasks, web app if built)."""
        run_server({}, host, port, token_stdin=token_stdin)

    @cli.command()
    def record(*, host: HostOption = None, port: PortOption = None) -> None:
        """Run the backend and record every game (files in the data folder's recordings/)."""
        run_server({"record_games": True}, host, port, token_stdin=False)

    @cli.command()
    def replay(
        recording: Annotated[
            Path, typer.Argument(exists=True, dir_okay=False, help="A .jsonl.gz recording.")
        ],
        *,
        speed: Annotated[ReplaySpeed, typer.Option(help="1x, 10x or instant.")] = (
            ReplaySpeed.REAL_TIME
        ),
        host: HostOption = None,
        port: PortOption = None,
    ) -> None:
        """Run the backend on a recorded game instead of the real one (no game needed)."""
        update: dict[str, object] = {"replay_file": recording, "replay_speed": speed}
        run_server(update, host, port, token_stdin=False)

    @cli.command()
    def anonymize(
        recording: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
        output: Annotated[Path, typer.Argument(help="Where to write the anonymized copy.")],
    ) -> None:
        """Write an anonymized copy of a recording (for fixtures and bug reports)."""
        if anonymizer is None:
            raise typer.BadParameter("anonymizing is not available in this build")
        size = anonymizer(recording, output)
        typer.echo(f"wrote {output} ({size} bytes)")


_MARKS = {
    CheckStatus.OK: "[ ok ]",
    CheckStatus.INFO: "[info]",
    CheckStatus.WARN: "[warn]",
    CheckStatus.FAIL: "[FAIL]",
}


def print_diagnosis(diagnosis: Diagnosis) -> None:
    """The checks, each fix under its check, then the routes."""
    for check in diagnosis.checks:
        typer.echo(f"{_MARKS[check.status]} {check.title}: {check.summary}")
        if check.fix is not None:
            typer.echo(f"       {check.fix}")
    if diagnosis.routes:
        typer.echo("Routes to the game:")
    for route in diagnosis.routes:
        used = " (configured)" if route.configured else ""
        typer.echo(f"  {route.source} {route.host}:{route.port}: {route.result.value}{used}")


def _add_doctor_command(
    cli: typer.Typer, app_factory: AppFactory, settings_factory: Callable[[], Settings]
) -> None:
    @cli.command()
    def doctor(
        *,
        probe: Annotated[
            bool, typer.Option(help="Also try every route to the game (start a game first).")
        ] = False,
    ) -> None:
        """Check the game sources, keys, models and disk (exit 1 when a check fails)."""
        application = app_factory(settings_factory())
        application.prepare_runtime()
        diagnosis = asyncio.run(application.diagnose(probe=probe))
        print_diagnosis(diagnosis)
        if diagnosis.failed:
            raise typer.Exit(1)
