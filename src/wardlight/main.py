"""Process entry point: wires the CLI to the composition root."""

from wardlight.adapters.inbound.cli.app import build_cli
from wardlight.bootstrap import Application, build_application, process_environment
from wardlight.config import Settings


def _build(settings: Settings) -> Application:
    return build_application(settings, process_environment(settings))


def main() -> None:
    """Run the `wardlight` command."""
    build_cli(_build)()
