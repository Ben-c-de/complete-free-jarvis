#!/usr/bin/env bash
# Holt die neueste Version. Einstellungen bleiben erhalten.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --ff-only
.venv/bin/pip install -q --disable-pip-version-check -U -r pi/requirements.txt
systemctl --user restart jarvis
echo "Jarvis ist aktuell und startet neu."
