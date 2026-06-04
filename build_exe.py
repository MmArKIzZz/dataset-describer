"""Build a single-file executable using PyInstaller (no manual coding needed).

Run via the one-click scripts ``build_exe.bat`` (Windows) or ``build.sh``
(macOS/Linux), which create a virtual environment, install dependencies and
then call this script. The binary appears in ``dist/``:

    * Windows:      dist/dataset-describer.exe
    * macOS/Linux:  dist/dataset-describer

Double-clicking it starts the local server and opens the browser.
PyInstaller does not cross-compile — build the .exe on Windows.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEP = ";" if sys.platform.startswith("win") else ":"


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller не установлен. Выполните: pip install pyinstaller")
        return 1

    # Bundle the web UI and the describer package as data.
    add_data = [
        f"{ROOT / 'static'}{SEP}static",
        f"{ROOT / 'describer'}{SEP}describer",
    ]

    # Packages PyInstaller's static analysis tends to miss.
    hidden = [
        "uvicorn", "uvicorn.logging", "uvicorn.loops", "uvicorn.loops.auto",
        "uvicorn.protocols", "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto", "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto", "uvicorn.lifespan",
        "uvicorn.lifespan.on", "fastapi", "starlette", "pydantic",
        "pandas", "openpyxl", "httpx", "anyio", "multipart",
    ]

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--name", "dataset-describer",
        "--collect-submodules", "uvicorn",
        "--collect-submodules", "describer",
    ]
    for d in add_data:
        cmd += ["--add-data", d]
    for h in hidden:
        cmd += ["--hidden-import", h]
    cmd.append(str(ROOT / "launch.py"))

    print("Команда сборки:\n  " + " ".join(cmd) + "\n")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
