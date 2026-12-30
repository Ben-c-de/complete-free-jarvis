#!/usr/bin/env bash
# Richtet Jarvis auf dem Raspberry Pi ein. Kann beliebig oft gestartet werden.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)

if [ "$(uname -m)" != "aarch64" ]; then
    echo "Jarvis braucht ein 64-Bit-System. Bitte 'Raspberry Pi OS (64-bit)' installieren."
    exit 1
fi
if [ "$(id -u)" = 0 ]; then
    echo "Bitte ohne sudo starten: bash pi/installieren.sh"
    exit 1
fi

echo "== 1/5 Systempakete"
sudo apt-get update -q
sudo apt-get install -y -q python3-venv libportaudio2 mpg123 curl bzip2 avahi-daemon alsa-utils
sudo usermod -aG audio "$USER"

echo "== 2/5 Python-Pakete"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q --disable-pip-version-check -r pi/requirements.txt

echo "== 3/5 Sprachmodelle (rund 600 MB, dauert beim ersten Mal)"
mkdir -p pi/modelle
cd pi/modelle
OWW=https://github.com/dscripka/openWakeWord/releases/download/v0.5.1
SHERPA=https://github.com/k2-fsa/sherpa-onnx/releases/download
for url in "$OWW/melspectrogram.onnx" "$OWW/embedding_model.onnx" "$OWW/hey_jarvis_v0.1.onnx" \
           "$SHERPA/asr-models/silero_vad.onnx"; do
    file=$(basename "$url")
    [ -f "$file" ] || { curl -fL --retry 3 -# -o "$file.teil" "$url" && mv "$file.teil" "$file"; }
done
for url in "$SHERPA/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2" \
           "$SHERPA/tts-models/vits-piper-de_DE-thorsten-medium.tar.bz2"; do
    folder=$(basename "$url" .tar.bz2)
    if [ ! -f "$folder/.fertig" ]; then
        curl -fL --retry 3 -# -o "$folder.teil" "$url"
        tar xjf "$folder.teil"
        rm "$folder.teil"
        touch "$folder/.fertig"
    fi
done
cd "$ROOT"

echo "== 4/5 Einstellungen"
systemctl --user stop jarvis 2>/dev/null || true
.venv/bin/python pi/einrichten_pi.py

echo "== 5/5 Autostart"
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/jarvis.service <<EOF
[Unit]
Description=Jarvis
After=pipewire.service wireplumber.service pipewire-pulse.service

[Service]
WorkingDirectory=$ROOT
ExecStart="$ROOT/.venv/bin/python" pi/jarvis_pi.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable jarvis
systemctl --user restart jarvis

echo
echo 'Fertig! Warte, bis Jarvis sich meldet, und sag dann "Hey Jarvis".'
echo "Zuschauen, was er versteht:  journalctl --user -u jarvis -f"
