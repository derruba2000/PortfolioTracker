from __future__ import annotations

import argparse
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT / "packaging" / "portfolio_tracker.spec"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
ONEDIR_NAME = "PortfolioTracker"
PNG_ICON_PATH = ROOT / "src" / "portfolio_management" / "assets" / "Icon_Portfolio_Tracker.png"
ICO_ICON_PATH = BUILD_DIR / "Icon_Portfolio_Tracker.ico"
TARGET_NAMES = (
    "portfolio-app",
    "portfolio-init-db",
    "portfolio-monitor",
    "portfolio-seed-db",
)
MACHO_MAGICS = {
    0xFEEDFACF,  # MH_MAGIC_64
    0xCFFAEDFE,  # MH_CIGAM_64
    0xCAFEBABE,  # FAT_MAGIC
    0xBEBAFECA,  # FAT_CIGAM
}


def exe_names() -> tuple[str, ...]:
    suffix = ".exe" if sys.platform == "win32" else ""
    return tuple(f"{name}{suffix}" for name in TARGET_NAMES)


def assert_supported_platform() -> None:
    if sys.platform not in {"win32", "darwin"}:
        raise SystemExit(f"Unsupported platform {sys.platform!r}; expected 'win32' or 'darwin'.")
    if struct.calcsize("P") != 8:
        raise SystemExit(f"64-bit Python is required (pointer_bytes={struct.calcsize('P')}).")


def verify_binary_format(bin_path: Path) -> None:
    if not bin_path.is_file():
        raise FileNotFoundError(f"Executable not found: {bin_path}")
    if sys.platform == "win32":
        with bin_path.open("rb") as fh:
            dos_header = fh.read(64)
            if len(dos_header) < 64 or dos_header[:2] != b"MZ":
                raise ValueError(f"{bin_path} is not a valid MZ executable")
            pe_offset = struct.unpack_from("<I", dos_header, 0x3C)[0]
            fh.seek(pe_offset)
            if fh.read(4) != b"PE\x00\x00":
                raise ValueError(f"{bin_path} is missing PE signature")
            machine = struct.unpack_from("<H", fh.read(20), 0)[0]
            if machine != 0x8664:
                raise ValueError(f"{bin_path} machine=0x{machine:04x}, expected 0x8664 (AMD64)")
            opt_magic = struct.unpack_from("<H", fh.read(2), 0)[0]
            if opt_magic != 0x020B:
                raise ValueError(f"{bin_path} optional magic=0x{opt_magic:04x}, expected 0x020B (PE32+)")
        return

    with bin_path.open("rb") as fh:
        header = fh.read(4)
        if len(header) < 4:
            raise ValueError(f"{bin_path} is truncated")
        magic_be = struct.unpack(">I", header)[0]
        magic_le = struct.unpack("<I", header)[0]
        if magic_be not in MACHO_MAGICS and magic_le not in MACHO_MAGICS:
            raise ValueError(f"{bin_path} is not a valid 64-bit Mach-O binary (magic={header.hex()})")
    if not os.access(bin_path, os.X_OK):
        raise PermissionError(f"{bin_path} is not marked executable")


def ensure_ico_icon() -> None:
    if not PNG_ICON_PATH.is_file():
        return
    from PIL import Image

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(PNG_ICON_PATH) as img:
        img.save(
            ICO_ICON_PATH,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    print(f"Generated icon: {ICO_ICON_PATH}")


def _clear_directory_contents(directory: Path) -> None:
    if not directory.is_dir():
        return
    for child in directory.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def cmd_build(clean: bool) -> int:
    assert_supported_platform()
    ensure_ico_icon()
    env = os.environ.copy()
    env["BUILD_MODE"] = "onedir"
    staging_dist = BUILD_DIR / "_dist"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--workpath",
        str(BUILD_DIR),
        "--distpath",
        str(staging_dist),
    ]
    if clean:
        cmd.append("--clean")
    cmd.append(str(SPEC_PATH))

    print("Running:", " ".join(cmd), "(BUILD_MODE=onedir)", flush=True)
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode != 0:
        return res.returncode

    out_dir = DIST_DIR / ONEDIR_NAME
    staged_out = staging_dist / ONEDIR_NAME
    out_dir.mkdir(parents=True, exist_ok=True)
    _clear_directory_contents(out_dir)
    for child in staged_out.iterdir():
        shutil.move(str(child), str(out_dir / child.name))

    print("\nBuilt executables:")
    for exe_name in exe_names():
        exe_path = out_dir / exe_name
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"  {exe_path} ({size_mb:.2f} MB)")
    return 0


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _run_checked(cmd: list[str], cwd: Path, env: dict[str, str], timeout: int = 90) -> None:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def verify_bundle_contents(out_dir: Path) -> None:
    internal_dir = out_dir / "_internal"
    required_paths = [
        internal_dir / "gradio",
        internal_dir / "gradio_client",
        internal_dir / "plotly",
        internal_dir / "portfolio_management" / "assets" / "Icon_Portfolio_Tracker.png",
        internal_dir / "deltalake",
        internal_dir / "arro3",
        internal_dir / "pyarrow",
        internal_dir / "curl_cffi",
        internal_dir / "certifi",
    ]
    if sys.platform == "win32":
        required_paths.append(internal_dir / "python312.dll")
    missing = [str(p) for p in required_paths if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "Missing expected bundled items in _internal:\n  " + "\n  ".join(missing)
        )
    print(
        f"  [Bundle OK] {internal_dir} contains gradio, gradio_client, plotly, "
        "app icon asset, deltalake, arro3, pyarrow, curl_cffi, certifi"
    )


def cmd_verify(target_dir: Path | None, static_only: bool) -> int:
    assert_supported_platform()
    out_dir = (target_dir or (DIST_DIR / ONEDIR_NAME)).resolve()
    print(f"Verifying executables in {out_dir}...")
    for exe_name in exe_names():
        exe_path = out_dir / exe_name
        verify_binary_format(exe_path)
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        if size_mb <= 0:
            raise ValueError(f"{exe_path} is empty")
        print(f"  [Binary OK] {exe_path} ({size_mb:.2f} MB)")

    verify_bundle_contents(out_dir)

    if static_only:
        return 0

    suffix = ".exe" if sys.platform == "win32" else ""
    try:
        with tempfile.TemporaryDirectory(prefix="pt_smoke_") as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "smoke.sqlite3"
            env = os.environ.copy()
            env["DATABASE_PATH"] = str(db_path)
            env["GRADIO_ANALYTICS_ENABLED"] = "False"
            env["PYTHONUNBUFFERED"] = "1"

            init_db_bin = out_dir / f"portfolio-init-db{suffix}"
            seed_db_bin = out_dir / f"portfolio-seed-db{suffix}"
            monitor_bin = out_dir / f"portfolio-monitor{suffix}"
            app_bin = out_dir / f"portfolio-app{suffix}"

            _run_checked([str(init_db_bin)], tmp_path, env)
            if not db_path.is_file():
                raise SystemExit(f"{init_db_bin.name} did not create smoke.sqlite3")
            print(f"  [Init DB OK] {init_db_bin.name}", flush=True)

            _run_checked([str(seed_db_bin)], tmp_path, env)
            print(f"  [Seed DB OK] {seed_db_bin.name}", flush=True)

            _run_checked([str(monitor_bin), "--help"], tmp_path, env)
            _run_checked([str(monitor_bin), "--once"], tmp_path, env)
            print(f"  [Monitor OK] {monitor_bin.name} (--help, --once)", flush=True)

            _run_checked([str(app_bin), "--help"], tmp_path, env)
            _run_checked([str(app_bin), "--check"], tmp_path, env, timeout=120)
            print(f"  [App Check OK] {app_bin.name} (--help, --check)", flush=True)

            # Verify default DATABASE_PATH fallback (no DATABASE_PATH env var or .env)
            default_home = tmp_path / "default_home"
            default_home.mkdir(parents=True, exist_ok=True)
            default_env = os.environ.copy()
            default_env.pop("DATABASE_PATH", None)
            default_env["HOME"] = str(default_home)
            default_env["USERPROFILE"] = str(default_home)
            default_env["GRADIO_ANALYTICS_ENABLED"] = "False"
            default_env["PYTHONUNBUFFERED"] = "1"
            _run_checked([str(app_bin), "--check"], default_home, default_env, timeout=120)
            default_db = default_home / ".portfolio_management" / "portfolio_management.sqlite3"
            if not default_db.is_file():
                raise SystemExit(f"{app_bin.name} --check did not create default DB at {default_db}")
            print(f"  [Default DB OK] {default_db}", flush=True)

            port = _pick_free_port()
            url = f"http://127.0.0.1:{port}/"
            smoke_log = tmp_path / "app_smoke.log"
            with smoke_log.open("w", encoding="utf-8", errors="replace") as log_fh:
                proc = subprocess.Popen(
                    [str(app_bin), "--host", "127.0.0.1", "--port", str(port)],
                    cwd=str(tmp_path),
                    env=env,
                    stdout=log_fh,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                try:
                    deadline = time.monotonic() + 120.0
                    ready = False
                    last_error = ""
                    while time.monotonic() < deadline:
                        if proc.poll() is not None:
                            log_text = smoke_log.read_text(encoding="utf-8", errors="replace") if smoke_log.is_file() else ""
                            raise SystemExit(
                                f"{app_bin.name} exited prematurely ({proc.returncode}):\n{log_text}"
                            )
                        try:
                            with urllib.request.urlopen(url, timeout=3) as resp:
                                body = resp.read().decode("utf-8", errors="replace")
                                if resp.status == 200 and "Portfolio Tracker" in body:
                                    ready = True
                                    break
                        except (urllib.error.URLError, TimeoutError, OSError) as exc:
                            last_error = str(exc)
                            time.sleep(0.5)
                    if not ready:
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=5)
                        log_text = smoke_log.read_text(encoding="utf-8", errors="replace") if smoke_log.is_file() else ""
                        raise SystemExit(
                            f"{app_bin.name} did not serve HTTP 200 on {url} within 120s ({last_error})\n"
                            f"APP LOG:\n{log_text}"
                        )
                    print(f"  [Live HTTP OK] {app_bin.name} served HTTP 200 at {url}", flush=True)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait(timeout=5)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 4551:
            print(
                f"  [BLOCKED BY APPLICATION CONTROL] Static and bundle checks passed, "
                f"but runtime execution was blocked by Windows Application Control (WinError 4551): {exc}"
            )
            return 2
        raise

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and verify release executables.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Compile release executables.")
    p_build.add_argument("--clean", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify built or installed executables.")
    p_verify.add_argument("--target-dir", type=Path, default=None)
    p_verify.add_argument("--static-only", action="store_true")

    args = parser.parse_args()
    if args.command == "build":
        return cmd_build(args.clean)
    if args.command == "verify":
        return cmd_verify(args.target_dir, args.static_only)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
