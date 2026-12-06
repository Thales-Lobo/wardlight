"""Guardrail shared by the game adapters: their code has no way to write (docs/RIOT_POLICY.md)."""

import ast
from pathlib import Path

HTTP_WRITES = {"post", "put", "patch", "delete", "request", "send", "stream", "build_request"}
FILE_WRITES = {"write_text", "write_bytes", "unlink", "rename", "replace", "chmod", "touch"}


def assert_no_write_path(package: Path) -> None:
    """No HTTP verb but `get`, no file write, and files opened only for reading (`rb`)."""
    for module in package.glob("*.py"):
        for node in ast.walk(ast.parse(module.read_text("utf-8"))):
            if isinstance(node, ast.Attribute):
                assert node.attr not in HTTP_WRITES, f"{module.name}: .{node.attr}"
                assert node.attr not in FILE_WRITES, f"{module.name}: .{node.attr}"
            calls_open = (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "open"
            )
            if calls_open:
                assert isinstance(node, ast.Call)
                modes = [a.value for a in node.args if isinstance(a, ast.Constant)]
                assert modes == ["rb"], f"{module.name}: open{modes}"
