#!/usr/bin/env bash
# ASSYAREF.DEV | GITHUB RECON — install the 'github-recon' command (Linux / macOS).
#
#   ./install.sh               link ~/.local/bin/github-recon -> this project's run.sh
#   ./install.sh --uninstall   remove that link
#
# Nothing is copied and no root access is needed: the command always runs this
# folder's code, so 'git pull' here updates it.
set -euo pipefail
cd "$(dirname "$0")"
PROJECT="$(pwd -P)"
BIN_DIR="${GITHUB_RECON_BIN:-$HOME/.local/bin}"
LINK="$BIN_DIR/github-recon"

if [ "${1:-}" = "--uninstall" ]; then
    if [ -L "$LINK" ]; then
        rm "$LINK"
        echo "[+] Removed $LINK"
    else
        echo "[*] $LINK is not installed."
    fi
    exit 0
fi

if [ -e "$LINK" ] && [ ! -L "$LINK" ]; then
    echo "[x] $LINK exists and is not a link made by this installer; refusing to overwrite it." >&2
    exit 1
fi

chmod +x "$PROJECT/run.sh"
mkdir -p "$BIN_DIR"
ln -sfn "$PROJECT/run.sh" "$LINK"
echo "[+] Installed: $LINK -> $PROJECT/run.sh"

case ":$PATH:" in
    *":$BIN_DIR:"*)
        echo "[+] Ready. Run:  github-recon            (interactive terminal)"
        echo "                 github-recon fastapi    (keyword search)"
        ;;
    *)
        rc="$HOME/.bashrc"
        [ -n "${ZSH_VERSION:-}" ] || [ "$(basename "${SHELL:-}")" = "zsh" ] && rc="$HOME/.zshrc"
        echo "[!] $BIN_DIR is not on your PATH yet. Add it once with:"
        echo
        echo "      echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> $rc && source $rc"
        echo
        echo "    then run:  github-recon"
        ;;
esac
