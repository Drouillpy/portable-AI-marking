#!/bin/bash
# Prepare le kit pour Mac (une seule fois, avec Internet) / prepares the kit for Mac (once, with Internet).
# Tout est installe dans ce dossier : rien n'est installe sur le Mac.
# Options : --complet (avec filigrane), --leger (sans filigrane). Sans option, le script pose la question.
set -e
cd "$(dirname "$0")"

PY="python_mac/bin/python3.12"

MODE="$1"
if [ "$MODE" != "--complet" ] && [ "$MODE" != "--leger" ]; then
    echo "1 = Full version, with invisible watermark on images / version complete, avec filigrane (about 1 GB)"
    echo "2 = Light version, without watermark / version legere, sans filigrane (about 200 MB)"
    read -r -p "1 or / ou 2 ? " REPONSE
    case "$REPONSE" in
        1) MODE="--complet" ;;
        2) MODE="--leger" ;;
        *) echo "Cancelled / annule."; exit 1 ;;
    esac
fi

echo; echo "=== 1/6 Portable Python / Python portable ==="
if [ ! -x "$PY" ]; then
    # puce du Mac (exacte meme si le Terminal tourne sous Rosetta)
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
        PUCE="aarch64"; VERSION="3.12.16"; DATE="20261215"
        EMPREINTE="608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255"
    else
        # derniere version avec Tk 8.6 : le glisser-deposer (tkdnd) n'existe pas pour Intel avec Tk 9
        PUCE="x86_64"; VERSION="3.12.12"; DATE="20251217"
        EMPREINTE="ad40de018063d74bdd77d969d780c98613694efed8f3d9e92f0ec78e1a190042"
    fi
    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    curl -fL --retry 3 --progress-bar -o "$TMP/python.tar.gz" \
        "https://github.com/astral-sh/python-build-standalone/releases/download/$DATE/cpython-$VERSION%2B$DATE-$PUCE-apple-darwin-install_only_stripped.tar.gz"
    echo "$EMPREINTE  $TMP/python.tar.gz" | shasum -a 256 -c -
    mkdir -p python_mac
    tar -xzf "$TMP/python.tar.gz" -C python_mac --strip-components 1
else
    echo "Already present / deja present."
fi

export PYTHONUTF8=1
if [ "$MODE" = "--leger" ]; then
    "$PY" app/preparer_mac.py --leger
else
    "$PY" app/preparer_mac.py
fi
