"""Entry point for the bundled executable.

Works both from source and when frozen by PyInstaller. When frozen, bundled
data (``app.py`` is imported as a module, ``static/`` and ``describer/`` are
unpacked next to the executable's temp dir), so we make sure that directory is
importable and that the app can find its static files.
"""

from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8000


def _base_dir() -> Path:
    # When frozen, PyInstaller unpacks data to sys._MEIPASS.
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def _open_browser() -> None:
    time.sleep(1.4)
    webbrowser.open(f"http://{HOST}:{PORT}/")


def main() -> None:
    base = _base_dir()
    # Ensure the bundled package and app module are importable.
    sys.path.insert(0, str(base))
    os.chdir(base)

    import uvicorn
    from app import app  # noqa: F401  (import to validate before serving)

    threading.Thread(target=_open_browser, daemon=True).start()
    print(f"Приложение запущено: http://{HOST}:{PORT}/  (закройте окно для остановки)")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
