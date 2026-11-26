#!/usr/bin/env bash
set -euo pipefail

EXT_DIR="/home/abuzad00/.local/share/gnome-shell/extensions/antigravity-avatar@abuzad00"
DATA_DIR="${HOME}/.local/share/antigravity-avatar"
VENV_DIR="${DATA_DIR}/.venv"
PLUGIN_DIR="${HOME}/.gemini/config/plugins/antigravity-avatar"

echo "[1/4] Compiling GNOME GSettings schemas..."
glib-compile-schemas --strict "${EXT_DIR}/schemas/"

echo "[2/4] Preparing data directories and executable bits..."
mkdir -p "${DATA_DIR}/memes" "${DATA_DIR}/tts_cache" "${DATA_DIR}/sfx_cache" "${DATA_DIR}/piper_models"
chmod +x "${EXT_DIR}/daemon/avatar_daemon.py" \
         "${PLUGIN_DIR}/scripts/avatar_mcp.py" \
         "${PLUGIN_DIR}/scripts/hook_handler.py"

echo "[3/4] Creating Python virtual environment (--system-site-packages for GI/AT-SPI2)..."
if [ ! -d "${VENV_DIR}" ]; then
    python3 -m venv --system-site-packages "${VENV_DIR}"
fi

echo "[4/4] Installing speech dependencies (faster-whisper + edge-tts)..."
"${VENV_DIR}/bin/pip" install --upgrade pip >/dev/null
"${VENV_DIR}/bin/pip" install faster-whisper edge-tts

if [ "${1:-}" = "--with-piper" ]; then
    echo "[Optional] Installing offline Piper TTS..."
    "${VENV_DIR}/bin/pip" install piper-tts
fi

echo ""
echo "Setup complete!"
echo "Next steps:"
echo "  1. Enable GNOME extension: gnome-extensions enable antigravity-avatar@abuzad00"
echo "     (If on Wayland and newly created, log out & log back in once so GNOME Shell discovers the new extension.)"
echo "  2. Restart Antigravity so the new plugin 'antigravity-avatar' is discovered."
echo "  3. Open extension preferences to add your Gemini Flash-Lite API key and tune CPU/GPU & meme settings."
