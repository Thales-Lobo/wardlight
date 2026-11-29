"""Process entry point: wires the CLI to the composition root."""

from wardlight.adapters.inbound.cli.app import build_cli
from wardlight.bootstrap import build_application


def main() -> None:
    """Run the `wardlight` command."""
    build_cli(build_application)()
