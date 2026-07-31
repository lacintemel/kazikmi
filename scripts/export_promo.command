#!/bin/zsh
set -euo pipefail

SCRIPT_DIR="${0:A:h}"
PROJECT_DIR="${SCRIPT_DIR:h}"
cd "$PROJECT_DIR"

if [[ ! -x ".venv/bin/python" ]]; then
    echo "Hata: Proje sanal ortamı bulunamadı: $PROJECT_DIR/.venv"
    exit 1
fi

if (( $# == 0 )); then
    OUTPUT="$PROJECT_DIR/exports/kazikmi-mvp-tanitim-1080p.webm"
    ".venv/bin/python" "scripts/export_promo.py" --output "$OUTPUT"
    open -R "$OUTPUT"
else
    ".venv/bin/python" "scripts/export_promo.py" "$@"
fi
