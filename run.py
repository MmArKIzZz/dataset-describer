"""Local launcher: starts the web server and opens the browser.

Usage:
    python run.py
"""

from __future__ import annotations

import threading
import time
import webbrowser

HOST = "127.0.0.1"
PORT = 8000


def _open_browser() -> None:
    time.sleep(1.2)
    webbrowser.open(f"http://{HOST}:{PORT}/")


def main() -> None:
    import uvicorn

    threading.Thread(target=_open_browser, daemon=True).start()
    print(f"Приложение запущено: http://{HOST}:{PORT}/  (Ctrl+C для остановки)")
    uvicorn.run("app:app", host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
