"""Render every Mermaid diagram in the repository's Markdown with mermaid-cli; fail on any error.

GitHub renders the same fenced ```mermaid blocks. Runs in Docker with a pinned image, locally
(`uv run poe docs`) and in CI (docs job). Usage: python scripts/check_diagrams.py [root]
"""

import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

IMAGE = (
    "minlag/mermaid-cli:12.0.1"
    "@sha256:18938e53497376d524e04b1fc0bf7b6d61a491ce9ff7032bb2855d57155acb10"
)
MMDC = "/home/mermaidcli/node_modules/.bin/mmdc -p /puppeteer-config.json"
FENCE = re.compile(r"^```mermaid[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
SKIP = {".git", ".venv", ".worktrees", "node_modules", "target", "dist", "build"}


def markdown_files(root: Path) -> Iterator[Path]:
    """Markdown files under root, outside tool and build directories."""
    for path in sorted(root.rglob("*.md")):
        if not SKIP.intersection(path.relative_to(root).parts):
            yield path


def diagrams(root: Path) -> Iterator[tuple[str, str]]:
    """(label, source) for each Mermaid block, labelled `file:line`."""
    for path in markdown_files(root):
        text = path.read_text(encoding="utf-8")
        for match in FENCE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            yield f"{path.relative_to(root)}:{line}", match.group(1)


def main() -> int:
    """Render all diagrams in one container; print each failure with its location."""
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    found = list(diagrams(root))
    with tempfile.TemporaryDirectory() as tmp:
        labels = {}
        for index, (label, source) in enumerate(found):
            (Path(tmp) / f"{index:03}.mmd").write_text(source, encoding="utf-8")
            labels[f"{index:03}.mmd"] = label
        Path(tmp).chmod(0o755)
        script = (
            'failed=0; for f in /in/*.mmd; do [ -e "$f" ] || continue; '
            f'{MMDC} -q -i "$f" -o "/tmp/$(basename "$f").svg" >/dev/null 2>/tmp/err '
            '|| { failed=1; echo "FAIL $(basename "$f")"; head -5 /tmp/err; }; done; exit $failed'
        )
        command = ["docker", "run", "--rm", "--network", "none", "-v", f"{tmp}:/in:ro"]
        result = subprocess.run(
            [*command, "--entrypoint", "sh", IMAGE, "-c", script],
            capture_output=True,
            text=True,
            check=False,
        )
    output = result.stdout
    for name, label in labels.items():
        output = output.replace(f"FAIL {name}", f"FAIL {label}")
    print(output.strip() or f"{len(found)} Mermaid diagrams rendered.")
    if result.returncode != 0 and not output.strip():
        print(result.stderr.strip(), file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
