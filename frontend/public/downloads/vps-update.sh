#!/usr/bin/env bash
# Update the Rox Taxi VPS from GitHub: pull, build the website safely, update the booking system, restart.
# First time:  sudo git clone <your-github-repo-url> /opt/roxtaxi-src
# Every update: sudo bash /opt/roxtaxi-src/scripts/vps-update.sh
set -uo pipefail
SRC="${SRC:-$(cd "$(dirname "$0")/.." && pwd)}"
WEBROOT="${WEBROOT:-}"
BACKEND="${BACKEND:-/var/www/easydrive/backend}"
SITE_URL="${SITE_URL:-https://roxtaxi.com}"
PORT="${PORT:-8001}"
say() { echo; echo "==> $*"; }
fail() { echo; echo "XX  $*"; exit 1; }
[ "$(id -u)" = 0 ] || fail "Run with sudo"
[ -d "$SRC/frontend" ] && [ -d "$SRC/backend" ] || { ls -la "$SRC"; fail "$SRC has no frontend/ and backend/ folders - re-run with SRC=/path/to/repo"; }
[ -f "$BACKEND/.env" ] || fail "No .env in $BACKEND - re-run with BACKEND=/path/to/backend"
if [ -z "$WEBROOT" ]; then
  WEBROOT=$(nginx -T 2>/dev/null | awk '$1=="root"{gsub(";","",$2); print $2}' | sort -u | while read -r r; do [ -f "$r/index.html" ] && grep -qi "rox" "$r/robots.txt" 2>/dev/null && echo "$r"; done | head -1)
fi
if [ -z "$WEBROOT" ]; then
  WEBROOT=$(find /var/www /srv /usr/share/nginx /home -maxdepth 4 -name robots.txt 2>/dev/null | xargs -r grep -li "Rox Taxi Service and Tours" | xargs -r -n1 dirname | grep -vE "/public$|/frontend|backup|$SRC" | head -1)
fi
[ -n "$WEBROOT" ] || fail "Could not find the website folder - re-run with WEBROOT=/path/to/folder"
echo "Website folder: $WEBROOT   Backend folder: $BACKEND"

say "Pulling the latest code from GitHub"
git -C "$SRC" pull --ff-only || fail "git pull failed"
git -C "$SRC" log -1 --format="Now at: %h %s" | cut -c1-120

say "Checking Node.js / Yarn"
if ! command -v node >/dev/null || [ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null && apt-get install -y -qq nodejs >/dev/null
fi
command -v yarn >/dev/null || { corepack enable 2>/dev/null || npm i -g yarn >/dev/null; }
echo "node $(node -v), yarn $(yarn -v)"

if [ "$(free -m | awk '/Mem:/{print $2}')" -lt 3500 ] && ! swapon --show | grep -q .; then
  say "Adding 3 GB swap so the build doesn't run out of memory"
  fallocate -l 3G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q "/swapfile" /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi

say "Building the website (the live site is untouched until this succeeds)"
cd "$SRC/frontend"
yarn install --frozen-lockfile --network-timeout 600000 >/tmp/rox-yarn.log 2>&1 || { tail -20 /tmp/rox-yarn.log; fail "yarn install failed"; }
rm -rf /tmp/rox-build
REACT_APP_BACKEND_URL="$SITE_URL" GENERATE_SOURCEMAP=false NODE_OPTIONS=--max-old-space-size=3072 BUILD_PATH=/tmp/rox-build \
  yarn build >/tmp/rox-build.log 2>&1 || { tail -30 /tmp/rox-build.log; fail "Website build failed - live site NOT changed"; }
[ -f /tmp/rox-build/index.html ] || fail "Build has no index.html - live site NOT changed"

say "Installing the website into $WEBROOT"
mkdir -p "$WEBROOT"
rsync -a --delete --exclude 'uploads/' /tmp/rox-build/ "$WEBROOT/"
rsync -a --ignore-existing /tmp/rox-build/uploads/ "$WEBROOT/uploads/" 2>/dev/null || true
chown -R www-data:www-data "$WEBROOT" 2>/dev/null || true

say "Updating the booking system in $BACKEND (your .env and uploads are kept)"
rsync -a --exclude '.env' --exclude 'uploads/' --exclude 'venv/' --exclude '__pycache__/' --exclude 'tests/' "$SRC/backend/" "$BACKEND/"
[ -x "$BACKEND/venv/bin/pip" ] || python3 -m venv "$BACKEND/venv"
PIP="$BACKEND/venv/bin/pip"
grep -vE "^(litellm|emergentintegrations)" "$BACKEND/requirements.txt" > /tmp/rox-req.txt
$PIP install -q -r /tmp/rox-req.txt || echo "Some packages failed - see above"
$PIP install -q "litellm==1.80.0" || $PIP install -q litellm
$PIP install -q emergentintegrations==0.2.0 --no-deps --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/

say "Restarting"
systemctl restart roxtaxi-backend
systemctl reload nginx
CODE=000
for i in $(seq 1 20); do CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/api/taxi-services"); [ "$CODE" = 200 ] && break; sleep 3; done
if [ "$CODE" = 200 ]; then echo; echo "SUCCESS - roxtaxi.com is updated"; else
  echo; echo "Website updated, but the booking system answered $CODE. Last lines:"; journalctl -u roxtaxi-backend -n 15 --no-pager; fi
