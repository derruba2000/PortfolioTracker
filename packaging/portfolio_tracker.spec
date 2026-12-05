# -*- mode: python ; coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import sysconfig
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_dynamic_libs,
    copy_metadata,
)


ROOT = Path(SPECPATH).resolve().parent
SRC_DIR = ROOT / "src"
ENTRYPOINTS_DIR = ROOT / "packaging" / "entrypoints"
RUNTIME_HOOKS = [str(ROOT / "packaging" / "pyi_rth_utf8.py")]
ICON_PATH = ROOT / "build" / "Icon_Portfolio_Tracker.ico"
PNG_ASSET_PATH = SRC_DIR / "portfolio_management" / "assets" / "Icon_Portfolio_Tracker.png"

BUILD_MODE = os.environ.get("BUILD_MODE", "onedir").strip().lower()
if BUILD_MODE not in {"onedir", "onefile"}:
    raise SystemExit(f"Unsupported BUILD_MODE={BUILD_MODE!r}; expected 'onedir' or 'onefile'.")

SITE_PACKAGES = Path(sysconfig.get_paths()["purelib"])
PLATLIB_PACKAGES = Path(sysconfig.get_paths()["platlib"])


def _find_package_dir(package_name: str) -> Path | None:
    for base in (PLATLIB_PACKAGES, SITE_PACKAGES):
        candidate = base / package_name
        if candidate.is_dir():
            return candidate
    return None


def collect_package_static(
    package_name: str,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[str]]:
    """Walk a package directory on disk without importing it (avoids blocked DLL loads)."""
    pkg_dir = _find_package_dir(package_name)
    if pkg_dir is None:
        return [], [], []

    datas: list[tuple[str, str]] = []
    binaries: list[tuple[str, str]] = []
    hiddenimports: list[str] = []

    for path in pkg_dir.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(pkg_dir)
        dest_dir = str(Path(package_name) / rel.parent)
        suffix = path.suffix.lower()

        if suffix == ".py":
            parts = list(rel.with_suffix("").parts)
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            mod_name = ".".join([package_name, *parts]) if parts else package_name
            hiddenimports.append(mod_name)
        elif suffix in {".pyc", ".pyo"}:
            continue
        elif suffix in {".pyd", ".dll", ".so", ".dylib"}:
            binaries.append((str(path), dest_dir))
        else:
            datas.append((str(path), dest_dir))

    return datas, binaries, sorted(set(hiddenimports))


def safe_copy_metadata(names: list[str]) -> list[tuple[str, str]]:
    collected: list[tuple[str, str]] = []
    for name in names:
        try:
            collected.extend(copy_metadata(name))
        except Exception:
            pass
    return collected


deltalake_datas, deltalake_binaries, deltalake_hidden = collect_package_static("deltalake")
arro3_datas, arro3_binaries, arro3_hidden = collect_package_static("arro3")

curl_datas, curl_binaries, curl_hidden = collect_all("curl_cffi")
pyarrow_binaries = collect_dynamic_libs("pyarrow")
pyarrow_datas = collect_data_files("pyarrow")

common_datas: list[tuple[str, str]] = []
for pkg in ("certifi", "tzdata", "pytz", "yfinance"):
    common_datas.extend(collect_data_files(pkg))

gradio_datas: list[tuple[str, str]] = []
for pkg in ("gradio", "gradio_client", "safehttpx", "groovy", "plotly"):
    gradio_datas.extend(collect_data_files(pkg))

app_metadata = safe_copy_metadata(
    [
        "gradio",
        "gradio_client",
        "safehttpx",
        "groovy",
        "fastapi",
        "starlette",
        "uvicorn",
        "pydantic",
        "pydantic_core",
        "huggingface_hub",
        "plotly",
        "deltalake",
        "arro3-core",
        "pyarrow",
        "yfinance",
        "SQLAlchemy",
        "cryptography",
        "scipy",
        "pandas",
        "numpy",
        "requests",
        "httpx",
        "narwhals",
    ]
)

monitor_metadata = safe_copy_metadata(
    [
        "deltalake",
        "arro3-core",
        "pyarrow",
        "yfinance",
        "SQLAlchemy",
        "cryptography",
        "pandas",
        "numpy",
        "requests",
    ]
)

base_db_hidden = [
    "sqlite3",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.dialects.sqlite.pysqlite",
    "sqlalchemy.sql.default_comparator",
    "cryptography.fernet",
    "_cffi_backend",
    "dotenv",
]

monitor_hidden = sorted(
    set(
        base_db_hidden
        + deltalake_hidden
        + arro3_hidden
        + curl_hidden
    )
)

app_hidden = sorted(
    set(
        monitor_hidden
        + [
            "uvicorn.logging",
            "uvicorn.loops",
            "uvicorn.loops.auto",
            "uvicorn.loops.asyncio",
            "uvicorn.protocols",
            "uvicorn.protocols.http",
            "uvicorn.protocols.http.auto",
            "uvicorn.protocols.http.h11_impl",
            "uvicorn.protocols.websockets",
            "uvicorn.protocols.websockets.auto",
            "uvicorn.protocols.websockets.websockets_impl",
            "uvicorn.lifespan",
            "uvicorn.lifespan.on",
            "uvicorn.lifespan.off",
            "anyio._backends._asyncio",
            "multipart",
            "python_multipart",
            "scipy._lib.messagestream",
            "scipy.special._cdflib",
            "narwhals",
        ]
    )
)

asset_datas = (
    [(str(PNG_ASSET_PATH), "portfolio_management/assets")]
    if PNG_ASSET_PATH.is_file()
    else []
)

app_datas = (
    asset_datas
    + gradio_datas
    + common_datas
    + pyarrow_datas
    + deltalake_datas
    + arro3_datas
    + curl_datas
    + app_metadata
)
app_binaries = deltalake_binaries + arro3_binaries + curl_binaries + pyarrow_binaries

monitor_datas = (
    common_datas
    + pyarrow_datas
    + deltalake_datas
    + arro3_datas
    + curl_datas
    + monitor_metadata
)
monitor_binaries = deltalake_binaries + arro3_binaries + curl_binaries + pyarrow_binaries

db_tool_datas = collect_data_files("tzdata") + safe_copy_metadata(["SQLAlchemy", "cryptography"])

app_icon = str(ICON_PATH) if ICON_PATH.is_file() else None

targets = [
    {
        "name": "portfolio-app",
        "script": str(ENTRYPOINTS_DIR / "portfolio_app_main.py"),
        "datas": app_datas,
        "binaries": app_binaries,
        "hiddenimports": app_hidden,
        "module_collection_mode": {"gradio": "py", "gradio_client": "py"},
        "icon": app_icon,
    },
    {
        "name": "portfolio-init-db",
        "script": str(ENTRYPOINTS_DIR / "portfolio_init_db_main.py"),
        "datas": db_tool_datas,
        "binaries": [],
        "hiddenimports": base_db_hidden,
        "module_collection_mode": {},
        "icon": None,
    },
    {
        "name": "portfolio-monitor",
        "script": str(ENTRYPOINTS_DIR / "portfolio_monitor_main.py"),
        "datas": monitor_datas,
        "binaries": monitor_binaries,
        "hiddenimports": monitor_hidden,
        "module_collection_mode": {},
        "icon": None,
    },
    {
        "name": "portfolio-seed-db",
        "script": str(ENTRYPOINTS_DIR / "portfolio_seed_db_main.py"),
        "datas": db_tool_datas,
        "binaries": [],
        "hiddenimports": base_db_hidden,
        "module_collection_mode": {},
        "icon": None,
    },
]

analyses = []
exes = []

for target in targets:
    a = Analysis(
        [target["script"]],
        pathex=[str(SRC_DIR)],
        binaries=target["binaries"],
        datas=target["datas"],
        hiddenimports=target["hiddenimports"],
        hookspath=[],
        hooksconfig={},
        runtime_hooks=RUNTIME_HOOKS,
        excludes=[],
        noarchive=False,
        optimize=0,
        module_collection_mode=target["module_collection_mode"],
    )
    pyz = PYZ(a.pure)
    if BUILD_MODE == "onedir":
        exe = EXE(
            pyz,
            a.scripts,
            [],
            exclude_binaries=True,
            name=target["name"],
            debug=False,
            bootloader_ignore_signals=False,
            strip=False,
            upx=False,
            console=True,
            icon=target["icon"] if sys.platform == "win32" else None,
        )
    else:
        exe = EXE(
            pyz,
            a.scripts,
            a.binaries,
            a.datas,
            [],
            name=target["name"],
            debug=False,
            bootloader_ignore_signals=False,
            strip=False,
            upx=False,
            runtime_tmpdir=None,
            console=True,
            icon=target["icon"] if sys.platform == "win32" else None,
        )
    analyses.append(a)
    exes.append(exe)

if BUILD_MODE == "onedir":
    collect_args: list[object] = []
    for exe, a in zip(exes, analyses):
        collect_args.extend([exe, a.binaries, a.datas])
    coll = COLLECT(
        *collect_args,
        strip=False,
        upx=False,
        name="PortfolioTracker",
    )
