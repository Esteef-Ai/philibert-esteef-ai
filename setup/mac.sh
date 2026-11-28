#!/bin/bash
# Philibert by Esteef.Ai - Mac (Apple silicon and Intel).
#
# Everything lives in this folder: its own Python, its own Ollama, its own models
# and data. Nothing is installed on the Mac and nothing listens beyond it.
# The first start downloads what the drive needs (once, so it needs the Internet);
# every start after that runs offline.
#
# UNTESTED ON A MAC SO FAR - written to mirror setup/windows.ps1 step for step.
set -u
FULL=0; [ "${1:-}" = "--full" ] && FULL=1
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# Everything this window shows also goes to data/logs/mac-start.log on the drive, so a
# problem can be read later on another computer (the Terminal window is easy to lose).
mkdir -p "$ROOT/data/logs"
LOG="$ROOT/data/logs/mac-start.log"
exec > >(tee -a "$LOG") 2>&1
echo
echo "======== $(date '+%Y-%m-%d %H:%M:%S')  macOS $(sw_vers -productVersion 2>/dev/null)  $(uname -m)  $(sysctl -n machdep.cpu.brand_string 2>/dev/null)  RAM $(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824 )) GB  free on drive: $(df -h "$ROOT" | awk 'NR==2{print $4}')"

case "$(uname -m)" in
  arm64) PYA="aarch64-apple-darwin"; RT="$ROOT/runtime/mac-arm64"; CRP="mac-arm64" ;;
  *)     PYA="x86_64-apple-darwin";  RT="$ROOT/runtime/mac-x64";   CRP="mac-x64" ;;
esac
# Per chip: the installer may have fetched these archives already (from a Windows
# PC, which cannot unpack Mac apps onto exFAT); they are unpacked here, on the Mac.
DL="$ROOT/runtime/_download/$CRP"
PY="$RT/python/bin/python3"
OL="$RT/ollama/ollama"
APP="$ROOT/app/NeuralDock_launcher.py"

# Pinned: what this version of Philibert was tested with.
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261003/cpython-3.11.17%2B20261003-$PYA-install_only.tar.gz"
OL_VER="v0.40.15"
OL_URL="https://github.com/ollama/ollama/releases/download/$OL_VER/ollama-darwin.tgz"
# The window: Chrome for Testing, Google's pinned Chromium builds, run from the drive.
CR_VER="156.0.8078.47"
CR_URL="https://storage.googleapis.com/chrome-for-testing-public/$CR_VER/$CRP/chrome-$CRP.zip"
CR="$RT/chromium/chrome-$CRP/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
# Speech (faster-whisper, piper-tts) as on Windows; onnxruntime is left to pip
# because 1.28 has no Intel-Mac build.
PKGS="psutil==7.2.2 websockets==15.0.1 pywebview==6.2.1 faster-whisper==1.2.1 ctranslate2==4.8.1 piper-tts==1.6.0"

step() { echo; echo "== $1"; }
fail() { echo; echo "!! $1"; read -r -p "Press Enter to close. " _; exit 1; }
fetch() {
  curl -L --fail --retry 10 --retry-all-errors --retry-delay 3 -C - -o "$2" "$1" \
    || fail "Could not download $(basename "$2"). The first start needs the Internet - connect and run this again."
}

echo "Philibert by Esteef.Ai - $ROOT"

# -- one Philibert per drive ---------------------------------------------------
# A second double-click would run setup twice against the same folders. The lock
# is a folder holding the owner's process id; a stale one (crash) is taken over.
# Running already, but an update changed its code since it started? Then it restarts itself to use it
# (closes, and comes back through this script) instead of only showing a window on the old code.
restart_if_outdated() {
  local port
  port="$(sed -n 's/.*"port": *\([0-9]*\).*/\1/p' "$ROOT/data/philibert.run.json" 2>/dev/null)"
  [ -n "$port" ] || return 1
  curl -s -m 5 -X POST -H "Content-Type: application/json" -d '{"if_outdated": true}' \
    "http://127.0.0.1:$port/api/philibert/restart" 2>/dev/null | grep -q '"restarting": *true'
}

LOCK="$ROOT/runtime/.philibert.lock"
mkdir -p "$ROOT/runtime"
if ! mkdir "$LOCK" 2>/dev/null; then
  if kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then
    if restart_if_outdated; then echo "Philibert is restarting to use its update."; exit 0; fi
    echo; echo "Philibert is already starting or running from this drive."
    echo "Its window will open by itself (the first start can take a while). You can close this one."
    read -r -p "Press Enter to close. " _; exit 0
  fi
  rm -rf "$LOCK"; mkdir "$LOCK"
fi
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT

# Already running (its setup window gone)? Open a window to it, not a second copy: two
# copies each kept a model server running and neither ever quit (2026-11-01). The running
# copy writes data/philibert.run.json; it counts only if it still answers.
RUNF="$ROOT/data/philibert.run.json"
if [ -f "$RUNF" ]; then
  RPID="$(sed -n 's/.*"pid": *\([0-9]*\).*/\1/p' "$RUNF")"
  RPORT="$(sed -n 's/.*"port": *\([0-9]*\).*/\1/p' "$RUNF")"
  RURL="$(sed -n 's/.*"url": *"\([^"]*\)".*/\1/p' "$RUNF")"
  if [ -n "$RPID" ] && kill -0 "$RPID" 2>/dev/null && curl -s -m 3 "http://127.0.0.1:$RPORT/api/status" >/dev/null; then
    if restart_if_outdated; then rm -rf "$LOCK"; exit 0; fi
    "$CR" --app="$RURL" --user-data-dir="$ROOT/data/browser/mac" --no-first-run --no-default-browser-check >/dev/null 2>&1 &
    exit 0
  fi
fi

# -- the drive's format: say so plainly instead of failing halfway --------------
FS="$(diskutil info "$ROOT" 2>/dev/null | awk -F': *' '/Type \(Bundle\)/{print $2}')"
case "$FS" in
  exfat|apfs|hfs) ;;
  ntfs)  fail "This drive is formatted NTFS: a Mac can read it but not save to it, so Philibert cannot run from it here. Back up the drive, reformat it as exFAT (Disk Utility), and run this again." ;;
  msdos) fail "This drive is formatted FAT32, which cannot hold files over 4 GB - every AI model is bigger. Back up the drive, reformat it as exFAT (Disk Utility), and run this again." ;;
  "")    ;;
  *)     echo "Note: this drive's format ($FS) has not been tested with Philibert; exFAT is recommended." ;;
esac
[ "$FS" = "apfs" ] || [ "$FS" = "hfs" ] && echo "Note: this drive is formatted for Mac only; Windows cannot read it. exFAT works on both."

# -- first run: Python -------------------------------------------------------
# Unpack an archive, downloading it first if it is not already here. The stamp
# files are written only after this succeeds, so a cut-off start resumes.
# -m: exFAT rejects some of the times stored in the archive.
unpack() {  # url file into expect
  if [ -f "$2" ] && tar -xmzf "$2" -C "$3" 2>/dev/null && [ -f "$4" ]; then rm -f "$2"; return; fi
  fetch "$1" "$2"
  tar -xmzf "$2" -C "$3" && [ -f "$4" ] || fail "Could not unpack $(basename "$2")."
  rm -f "$2"
}

if [ ! -f "$RT/python/.philibert-ready" ]; then
  step "First start: getting Python for this drive (about 20 MB)"
  mkdir -p "$DL" "$RT"
  unpack "$PY_URL" "$DL/python.tar.gz" "$RT" "$PY"
  echo ok > "$RT/python/.philibert-ready"
fi
export PYTHONNOUSERSITE=1      # never pick up the Mac's own Python packages
export TMPDIR="$ROOT/runtime/_download/tmp"; mkdir -p "$TMPDIR"   # keep even pip's scratch on the drive

STAMP="$RT/python/.philibert-packages"
if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$PKGS" ]; then
  step "Installing the app's Python packages onto the drive"
  # shellcheck disable=SC2086
  "$PY" -m pip install --no-cache-dir --disable-pip-version-check --no-warn-script-location $PKGS \
    || fail "Could not install the Python packages. The first start needs the Internet."
  printf '%s' "$PKGS" > "$STAMP"
fi

# "Retro Vault only" (Setup's no-AI choice): no Ollama and no models
NOAI=0
grep -q '"retro_only": *true' "$ROOT/data/install.json" 2>/dev/null && NOAI=1

# -- first run: Ollama -------------------------------------------------------
OLSTAMP="$RT/ollama/.philibert-version"
if [ "$NOAI" = 0 ] && { [ ! -f "$OLSTAMP" ] || [ "$(cat "$OLSTAMP")" != "$OL_VER" ]; }; then
  step "First start: getting Ollama, which runs the AI models (about 170 MB)"
  mkdir -p "$DL" "$RT/ollama"
  unpack "$OL_URL" "$DL/ollama.tgz" "$RT/ollama" "$OL"
  chmod +x "$RT/ollama/ollama" "$RT/ollama/llama-server" 2>/dev/null
  printf '%s' "$OL_VER" > "$OLSTAMP"
fi

# -- first run: the window (a Chromium of our own, so every PC looks the same) --
CRSTAMP="$RT/chromium/.philibert-version"
if [ ! -f "$CRSTAMP" ] || [ "$(cat "$CRSTAMP")" != "$CR_VER" ]; then
  step "First start: getting Philibert's window (about 160 MB)"
  mkdir -p "$DL" "$RT/chromium"
  # curl downloads are not quarantined, so the app starts without a Gatekeeper prompt
  [ -f "$DL/chromium.zip" ] || fetch "$CR_URL" "$DL/chromium.zip"
  ditto -x -k "$DL/chromium.zip" "$RT/chromium" && [ -f "$CR" ] || fail "Could not unpack the window."
  rm -f "$DL/chromium.zip"
  printf '%s' "$CR_VER" > "$CRSTAMP"
fi

# -- data: created once, never overwritten -----------------------------------
DATA="$ROOT/data"
mkdir -p "$DATA/vault" "$DATA/exports" "$ROOT/secrets"
[ -f "$DATA/neuraldock_config.json" ] || cp "$ROOT/setup/default_config.json" "$DATA/neuraldock_config.json"
# a new drive's vault starts with a few welcome notes - never over the user's own
if [ -z "$(find "$DATA/vault" -name '*.md' -print -quit 2>/dev/null)" ]; then
  cp -R "$ROOT/setup/welcome_vault/." "$DATA/vault/"
fi

# -- run ---------------------------------------------------------------------
# The first free port from $1 up: two Philibert drives (or anything else on the
# usual port) must never answer for each other.
free_port() {
  p=$1
  while [ "$p" -lt $(( $1 + 20 )) ]; do
    lsof -nP -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1 || { echo "$p"; return; }
    p=$(( p + 1 ))
  done
  fail "No free network port for Philibert on this Mac (tried $1-$(( $1 + 19 )))."
}
OLPORT="$(free_port 11435)"
NDPORT="$(free_port 7790)"
export OLLAMA_MODELS="$ROOT/models"
export OLLAMA_HOST="127.0.0.1:$OLPORT"
export OLLAMA_FLASH_ATTENTION=1
export OLLAMA_KV_CACHE_TYPE=q8_0
export OLLAMA_NOPRUNE=1          # never delete model files on start
export OLLAMA_LOAD_TIMEOUT=30m   # a USB hard drive can take minutes to load a big model

# Speech models and voices live on the drive too.
export HF_HOME="$ROOT/speech/hf"
export ND_VOICES_DIR="$ROOT/speech/voices"
# Whisper as plain folders: exFAT cannot hold the Hugging Face cache's symlinks.
export ND_WHISPER_DIR="$ROOT/speech/whisper"
export HF_HUB_DISABLE_TELEMETRY=1

export PHILIBERT_ROOT="$ROOT"
export ND_PORTABLE=1
export ND_DATA_DIR="$DATA"
export ND_OLLAMA_URL="http://127.0.0.1:$OLPORT"
export ND_OLLAMA_EXE="$OL"
export ND_PORT="$NDPORT"
if [ "$FULL" = 1 ]; then export ND_START_PATH=/full; else export ND_START_PATH=""; fi
# The drive's Chromium, with its profile on the drive: nothing lands in the Mac's browser.
export ND_BROWSER_EXE="$CR"
export ND_BROWSER_PROFILE="$DATA/browser/mac"

if [ "$NOAI" = 1 ]; then
  trap 'rm -rf "$LOCK"' EXIT
else
"$OL" serve >/dev/null 2>&1 &
OLPID=$!
# Take Ollama and its model runners down with us, however we exit, and free the
# drive's lock (one EXIT trap only: a second `trap ... EXIT` replaces the first).
trap 'pkill -P $OLPID 2>/dev/null; kill $OLPID 2>/dev/null; rm -rf "$LOCK"' EXIT

for _ in $(seq 1 60); do
  curl -s -m 2 "http://127.0.0.1:$OLPORT/api/version" >/dev/null && break
  sleep 0.5
done

"$PY" "$ROOT/app/nd_philibert.py" --first-run || {
  echo "Some models or speech files could not be downloaded. Philibert will start anyway;"
  echo "connect to the Internet and pick a model in the list to download it."
}
fi

export HF_HUB_OFFLINE=1      # from here on, speech uses only what is on the drive
"$PY" "$APP"
