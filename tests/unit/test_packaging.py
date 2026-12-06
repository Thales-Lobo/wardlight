import importlib.util
import json
from pathlib import Path

from tests.conftest import REPO_ROOT


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "packaging" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_updater_manifest_points_to_the_release_asset(tmp_path: Path) -> None:
    installer = tmp_path / "Wardlight_0.2.0_x64-setup.exe"
    installer.write_bytes(b"MZ")
    (tmp_path / "Wardlight_0.2.0_x64-setup.exe.sig").write_text("c2lnbmF0dXJl\n", encoding="utf-8")
    manifest = load("updater_manifest").manifest("0.2.0", "v0.2.0", installer)
    windows = manifest["platforms"]["windows-x86_64"]
    assert manifest["version"] == "0.2.0"
    assert windows["signature"] == "c2lnbmF0dXJl"
    assert windows["url"].endswith("/releases/download/v0.2.0/Wardlight_0.2.0_x64-setup.exe")
    assert manifest["pub_date"].endswith("+00:00")


def test_docker_pnpm_matches_the_web_package_manager() -> None:
    web = json.loads((REPO_ROOT / "web" / "package.json").read_text(encoding="utf-8"))
    pin = REPO_ROOT / "packaging" / "pnpm"
    wanted = json.loads((pin / "package.json").read_text(encoding="utf-8"))["dependencies"]["pnpm"]
    locked = json.loads((pin / "package-lock.json").read_text(encoding="utf-8"))
    assert web["packageManager"] == f"pnpm@{wanted}"
    assert locked["packages"]["node_modules/pnpm"]["version"] == wanted
