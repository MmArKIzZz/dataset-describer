#!/usr/bin/env bash
# One-click build of the dataset-describer executable on macOS/Linux.
# Requires Python 3.10+.
set -e
cd "$(dirname "$0")"

echo "============================================================"
echo "  Building dataset-describer"
echo "============================================================"

PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python
command -v "$PY" >/dev/null 2>&1 || { echo "[ERROR] Python 3.10+ not found"; exit 1; }
echo "[0/4] Using: $($PY --version)"

echo "[1/4] Creating virtual environment..."
"$PY" -m venv .venv

echo "[2/4] Installing dependencies (may take a few minutes)..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install pyinstaller

echo "[3/4] Building executable..."
.venv/bin/python build_exe.py

echo "[4/4] Checking result..."
if [ -f "dist/dataset-describer" ]; then
  echo
  echo "============================================================"
  echo "  DONE. Executable created: $(pwd)/dist/dataset-describer"
  echo "  Run it to launch (a browser tab will open)."
  echo "============================================================"
else
  echo "[ERROR] dist/dataset-describer was not created. See messages above."
fi
