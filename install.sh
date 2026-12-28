#!/usr/bin/env bash
# Installs everything the AI Box needs on a Raspberry Pi 4 or 5 with Raspberry Pi OS Lite (64-bit).
#   bash install.sh "$HOME/Course 2026"
# Safe to run again: finished steps are skipped. It never changes your lectures.
set -Eeuo pipefail
BOX="$(dirname "$(readlink -f "$0")")"
COURSE="$(readlink -m "${1:-$HOME/Course 2026}")"
step() { printf '\n== %s\n' "$*"; }
trap 'printf "\nSTOPPED at line %s. Fix the message above and run it again, it goes on from here.\n" "$LINENO"' ERR

step "1/6 Checking"
[ "$(getconf LONG_BIT)" = 64 ] || { echo "Please install the 64-bit Raspberry Pi OS."; exit 1; }
[ -d "$COURSE" ] || { echo "Course folder not found: $COURSE"; exit 1; }
FREE=$(df -Pk "$HOME" | awk 'NR==2{print int($4/1048576)}')
[ "$FREE" -ge 5 ] || command -v dsh >/dev/null || { echo "Only $FREE GB free, 5 GB are needed."; exit 1; }
echo "course: $COURSE, free space: $FREE GB"

step "2/6 System programs"
sudo -n true 2>/dev/null || { echo "Type your password once. You do not see it while you type, that is normal."; sudo true; } || {
  echo "Your password is needed. Run this in your own terminal, over SSH with: ssh -t"; exit 1; }
while sleep 60 && kill -0 $$; do sudo -n -v || true; done >/dev/null 2>&1 &    # so that it does not ask again after five minutes
AWAKE=$!
trap 'kill $AWAKE 2>/dev/null || true' EXIT
sudo apt-get update -qq
GPIO=""; [ ! -e /proc/device-tree/model ] || GPIO="python3-gpiozero python3-lgpio"   # the button, only on a real Raspberry Pi
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl bzip2 python3-venv alsa-utils bubblewrap ripgrep fontconfig fonts-lohit-deva python3-pil $GPIO

step "3/6 Voice output (Hindi voice, works inside the box)"
"$BOX/venv/bin/python" -m pip --version >/dev/null 2>&1 || python3 -m venv --clear --system-site-packages "$BOX/venv"
"$BOX/venv/bin/python" -m pip install -q numpy "sherpa-onnx>=1.12,<2"
GET=https://github.com/k2-fsa/sherpa-onnx/releases/download
mkdir -p "$BOX/voice"
[ -f "$BOX/voice/silero_vad.onnx" ] || { curl -fsSL -o "$BOX/voice/vad.part" $GET/asr-models/silero_vad.onnx; mv "$BOX/voice/vad.part" "$BOX/voice/silero_vad.onnx"; }
HINDI=vits-piper-hi_IN-rohan-medium
[ -d "$BOX/voice/$HINDI" ] || { mkdir -p "$BOX/voice/part"; curl -fsSL $GET/tts-models/$HINDI.tar.bz2 | tar -xj -C "$BOX/voice/part"; mv "$BOX/voice/part/$HINDI" "$BOX/voice/"; rmdir "$BOX/voice/part"; }

step "4/6 FreeLLMAPI (free AI models and voice input)"
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sudo sh
curl -fsS -m 3 -o /dev/null http://127.0.0.1:3001 || curl -fsSL https://freellmapi.co/install.sh | sudo env HOME="$HOME" bash

step "5/6 DeepSeek Harness"
NODE=$(node -p 'process.versions.node' 2>/dev/null || echo 0)
[ "$(printf '24.22.3\n%s\n' "$NODE" | sort -V | head -1)" = 24.22.3 ] || {
  curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash -; sudo apt-get install -y -qq nodejs; }
command -v dsh >/dev/null || sudo npm install -g --silent @deepseek-ai/dsh
mkdir -p "$HOME/.dsh/profiles/headless"        # a teacher who may read your lectures, never change them
cat > "$HOME/.dsh/profiles/headless/cordis.patch.yml" <<'YAML'
- id: system-prompt
  config:
    personaPrefix: You are a warm, experienced teacher who talks with one student. You follow AGENTS.md exactly.
- id: permission-presets
  config:
    presets:
      read-only: { sandbox: read-only, approval: never }
      workspace-write: { sandbox: workspace-write, approval: never }
    defaultPreset: read-only
YAML

step "6/6 Start by itself when the box is switched on"
[ -f "$BOX/settings.txt" ] || printf 'COURSE=%s\nMIC=auto\nSPEAKER=auto\nBUTTON=17\n' "$COURSE" > "$BOX/settings.txt"
sudo tee /etc/systemd/system/aibox.service >/dev/null <<UNIT
[Unit]
Description=AI Box
After=network-online.target docker.service sound.target
Conflicts=getty@tty1.service
[Service]
User=$USER
ExecStartPre=+-/bin/sh -c 'printf "\\033[2J\\033[?25l" > /dev/tty1'
ExecStart="$BOX/venv/bin/python" -u "$BOX/aibox.py"
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable -q aibox
RULE=$(mktemp)        # without a password the box may do only these two things: switch itself off, and start its own program again
echo "$USER ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl restart aibox" > "$RULE"
sudo visudo -cqf "$RULE"
sudo install -m 440 "$RULE" /etc/sudoers.d/aibox
rm "$RULE"

printf '\nInstalled. Now add your free keys and run:  %s/venv/bin/python %s/aibox.py key\n' "$BOX" "$BOX"
