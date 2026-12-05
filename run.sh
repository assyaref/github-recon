#!/usr/bin/env bash
# ASSYAREF.DEV | GITHUB RECON v2.0.0 — launcher for Linux / macOS
# Creates .venv, installs dependencies once, prepares .env, then starts the app.
# Arguments are passed through:  ./run.sh fastapi -n 10
set -euo pipefail
# resolve symlinks so the 'github-recon' command (a link made by install.sh) finds the project
SELF="$0"
while [ -L "$SELF" ]; do
    target="$(readlink "$SELF")"
    case "$target" in
        /*) SELF="$target" ;;
        *) SELF="$(dirname "$SELF")/$target" ;;
    esac
done
cd "$(dirname "$SELF")"

fail() {
    echo "[x] $*" >&2
    exit 1
}

# pick a Python 3.11+ interpreter
PY=""
for cand in python3.13 python3.12 python3.11 python3 python; do
    if command -v "$cand" >/dev/null 2>&1 &&
        "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PY="$cand"
        break
    fi
done
[ -n "$PY" ] || fail "Python 3.11+ not found. Install it (e.g. 'sudo apt install python3.11 python3.11-venv') and retry."

if [ ! -x ".venv/bin/python" ]; then
    echo "[*] Creating virtual environment with $PY..."
    "$PY" -m venv .venv || fail "venv creation failed. On Debian/Ubuntu install the venv package: sudo apt install python3-venv"
fi

if [ ! -f ".venv/.deps-installed" ]; then
    echo "[*] Installing dependencies..."
    .venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || fail "pip install failed."
    echo ok > .venv/.deps-installed
fi

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp .env.example .env
fi
[ -f ".env" ] && chmod 600 .env  # the token in .env is readable by your account only

exec .venv/bin/python main.py "$@"
