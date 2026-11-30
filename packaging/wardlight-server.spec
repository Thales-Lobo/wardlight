# PyInstaller spec for the desktop sidecar: a one-folder build (not one-file, see docs/adr/0002).
# Build: uv run --group desktop pyinstaller packaging/wardlight-server.spec --noconfirm \
#            --distpath build/sidecar --workpath build/pyinstaller
# Output: build/sidecar/wardlight-server/ (bundled by Tauri as the `sidecar/` resource).
import os

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # noqa: F821 - provided by PyInstaller

hiddenimports = [
    *collect_submodules("uvicorn"),
    *collect_submodules("wardlight"),
    # SQLAlchemy loads the SQLite dialects and the async driver by name at runtime.
    *collect_submodules("sqlalchemy.dialects.sqlite"),
    "aiosqlite",
]
MIGRATIONS = os.path.join("wardlight", "adapters", "outbound", "storage", "migrations")
datas = [
    (os.path.join(ROOT, "certs", "riotgames.pem"), "certs"),
    # Alembic loads env.py and versions/*.py from disk, not from the PYZ archive.
    (os.path.join(ROOT, "src", MIGRATIONS), MIGRATIONS),
    *copy_metadata("wardlight"),
]

a = Analysis(  # noqa: F821
    [os.path.join(SPECPATH, "sidecar_entry.py")],  # noqa: F821
    pathex=[os.path.join(ROOT, "src")],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "IPython", "hypothesis"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="wardlight-server",
    console=True,  # stdin/stdout carry the handshake; the shell starts it with CREATE_NO_WINDOW
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="wardlight-server", upx=False)  # noqa: F821
