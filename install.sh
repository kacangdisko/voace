#!/usr/bin/env bash
# Voace installer for macOS and Linux. Run in Terminal:
#   curl -fsSL https://raw.githubusercontent.com/kacangdisko/voace/main/install.sh | bash
# Installs into ~/Voace (VOACE_DIR to change). Run it again to update: models/ and data/ are kept.
set -euo pipefail
REPO="kacangdisko/voace"
DIR="${VOACE_DIR:-$HOME/Voace}"
ZIP="${VOACE_ZIP:-https://github.com/$REPO/releases/latest/download/voace.zip}"

echo "==> Installing Voace into $DIR"
command -v unzip >/dev/null || { echo "Please install unzip first."; exit 1; }
mkdir -p "$DIR"
tmp="$(mktemp -d)"
if [ -f "$ZIP" ]; then cp "$ZIP" "$tmp/voace.zip"; else curl -fL --progress-bar "$ZIP" -o "$tmp/voace.zip"; fi
unzip -qo "$tmp/voace.zip" -d "$DIR"
rm -rf "$tmp"
cd "$DIR"

echo "==> Python 3.12 and packages (via uv)"
if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

echo "==> Speech models (about 1 GB the first time)"
.venv/bin/python scripts/download_models.py --whisper

chmod +x start.command
if [ "$(uname)" = "Darwin" ] && [ -d "$HOME/Desktop" ]; then
  printf '#!/usr/bin/env bash\nexec "%s/start.command"\n' "$DIR" > "$HOME/Desktop/Voace.command"
  chmod +x "$HOME/Desktop/Voace.command"
  where="double-click Voace on your Desktop"
else
  where="run $DIR/start.command"
fi
echo
echo "Voace is installed. To start it, $where."
echo "It opens http://localhost:8000 in your browser (use Chrome, Edge or Safari, not Firefox)."
echo "PowerPoint slides need LibreOffice (libreoffice.org); PDF slides work without it."
