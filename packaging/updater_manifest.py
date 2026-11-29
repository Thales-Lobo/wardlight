"""Write the Tauri updater manifest (`latest.json`) for a release.

Usage: python packaging/updater_manifest.py <version> <tag> <installer.exe> > latest.json
The signature is read from `<installer.exe>.sig`, produced by `tauri build` when
`bundle.createUpdaterArtifacts` is on and the signing key is in the environment.
"""

import datetime
import json
import sys
from pathlib import Path

REPOSITORY = "https://github.com/Thales-Lobo/wardlight"


def manifest(version: str, tag: str, installer: Path) -> dict[str, object]:
    """Manifest the desktop app polls for updates (plugins.updater.endpoints in tauri.conf.json)."""
    signature = installer.with_name(installer.name + ".sig").read_text(encoding="utf-8").strip()
    return {
        "version": version,
        "notes": f"{REPOSITORY}/releases/tag/{tag}",
        "pub_date": datetime.datetime.now(datetime.UTC).replace(microsecond=0).isoformat(),
        "platforms": {
            "windows-x86_64": {
                "signature": signature,
                "url": f"{REPOSITORY}/releases/download/{tag}/{installer.name}",
            }
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 4:  # noqa: PLR2004
        sys.stderr.write(__doc__ or "")
        raise SystemExit(2)
    version_arg, tag_arg, installer_arg = sys.argv[1:]
    json.dump(manifest(version_arg, tag_arg, Path(installer_arg)), sys.stdout, indent=2)
    sys.stdout.write("\n")
