#!/usr/bin/env bash
# Rox Taxi: update the VPS from GitHub (roxfam/rox-taxi).
#   First time:   sudo git clone https://github.com/roxfam/rox-taxi.git /opt/roxtaxi-src
#   Every update: sudo bash /opt/roxtaxi-src/scripts/vps-update.sh
# Only touches the roxtaxi.com website folder and the Rox booking-system folder. Never edits nginx settings.
set -uo pipefail
CONF=/etc/roxtaxi-deploy.conf
[ -f "$CONF" ] && . "$CONF"
REPO="${REPO:-https://github.com/roxfam/rox-taxi.git}"
SRC="${SRC:-/opt/roxtaxi-src}"
DOMAIN="${DOMAIN:-roxtaxi.com}"
WEBROOT="${WEBROOT:-}"
BACKEND="${BACKEND:-}"
SERVICE="${SERVICE:-}"
PORT="${PORT:-}"
TS=$(date +%Y%m%d-%H%M%S)
say() { echo; echo "==> $*"; }
fail() { echo; echo "XX  $*"; exit 1; }
[ "$(id -u)" = 0 ] || fail "Run with sudo"

say "Getting the latest code from GitHub ($REPO)"
if [ -d "$SRC/.git" ]; then
  git -C "$SRC" fetch --quiet origin || fail "git fetch failed (check GitHub login)"
  BR=$(git -C "$SRC" symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##'); BR=${BR:-main}
  git -C "$SRC" reset --quiet --hard "origin/$BR" || fail "Could not update $SRC"
else
  git clone --quiet "$REPO" "$SRC" || fail "git clone failed (check GitHub login)"
fi
git -C "$SRC" log -1 --format="Now at: %h  %s  (%cd)" | cut -c1-140
[ -d "$SRC/frontend" ] && [ -d "$SRC/backend" ] || fail "$SRC has no frontend/ and backend/ folders"

say "Reading the $DOMAIN settings from nginx (read-only)"
BLOCK=$(nginx -T 2>/dev/null | awk -v d="$DOMAIN" '
  /^[[:space:]]*server[[:space:]]*\{/ {buf=""; depth=0; inblk=1}
  inblk {buf=buf $0 "\n"; n=gsub(/\{/,"{"); m=gsub(/\}/,"}"); depth+=n-m;
         if (depth==0) { if (buf ~ ("server_name[^;]*" d)) print buf; inblk=0 } }')
[ -n "$WEBROOT" ] || WEBROOT=$(echo "$BLOCK" | awk '$1=="root"{gsub(";","",$2); print $2}' | grep -v "acme\|/var/www/html$" | head -1)
[ -n "$PORT" ] || PORT=$(echo "$BLOCK" | grep -oE 'proxy_pass[[:space:]]+http://(127\.0\.0\.1|localhost):[0-9]+' | head -1 | grep -oE '[0-9]+$')
[ -n "$WEBROOT" ] || fail "No website folder (root) found for $DOMAIN in nginx. Re-run with WEBROOT=/path"
case "$WEBROOT" in *easydrive*) fail "Website folder $WEBROOT looks like EasyDrive, not Rox. Re-run with WEBROOT=/path";; esac
echo "Website folder: $WEBROOT"
echo "Booking system port: ${PORT:-not found}"

if [ -z "$SERVICE" ] && [ -n "$PORT" ]; then
  SERVICE=$(grep -lE -- "--port[ =]$PORT\b" /etc/systemd/system/*.service 2>/dev/null | grep -v easydrive | head -1 | xargs -r basename | sed 's/\.service$//')
fi
if [ -z "$BACKEND" ] && [ -n "$SERVICE" ]; then
  BACKEND=$(systemctl show -p WorkingDirectory --value "$SERVICE" 2>/dev/null)
fi
case "$BACKEND" in *easydrive*) echo "Skipping $BACKEND - it looks like EasyDrive, not Rox"; BACKEND=""; SERVICE="";; esac
echo "Booking system service: ${SERVICE:-not found}   folder: ${BACKEND:-not found}"

if [ "$(free -m | awk '/Mem:/{print $2}')" -lt 3500 ] && ! swapon --show | grep -q .; then
  say "Adding 3 GB swap so the build has enough memory"
  fallocate -l 3G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q "/swapfile" /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi
if ! command -v node >/dev/null || [ "$(node -v | tr -d v | cut -d. -f1)" -lt 18 ]; then
  say "Installing Node.js 20"
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null && apt-get install -y -qq nodejs >/dev/null
fi
command -v yarn >/dev/null || { corepack enable 2>/dev/null || npm i -g yarn >/dev/null; }

say "Building the website (live site is not touched unless this succeeds)"
cd "$SRC/frontend"
yarn install --frozen-lockfile --network-timeout 600000 >/tmp/rox-yarn.log 2>&1 || { tail -20 /tmp/rox-yarn.log; fail "yarn install failed - live site NOT changed"; }
rm -rf /tmp/rox-build
REACT_APP_BACKEND_URL="https://$DOMAIN" GENERATE_SOURCEMAP=false NODE_OPTIONS=--max-old-space-size=3072 BUILD_PATH=/tmp/rox-build \
  yarn build >/tmp/rox-build.log 2>&1 || { tail -30 /tmp/rox-build.log; fail "Website build failed - live site NOT changed"; }
[ -f /tmp/rox-build/index.html ] || fail "Build has no index.html - live site NOT changed"

say "Publishing the website to $WEBROOT (old version saved to /root/roxtaxi-backups)"
mkdir -p /root/roxtaxi-backups "$WEBROOT"
tar -czf "/root/roxtaxi-backups/website-$TS.tgz" -C "$WEBROOT" . 2>/dev/null
rsync -a --delete --exclude 'uploads/' /tmp/rox-build/ "$WEBROOT/"
chown -R www-data:www-data "$WEBROOT" 2>/dev/null || true

if [ -n "$BACKEND" ] && [ -f "$BACKEND/.env" ]; then
  say "Updating the booking system in $BACKEND (.env and uploads kept; old version saved)"
  tar -czf "/root/roxtaxi-backups/backend-$TS.tgz" --exclude=venv --exclude=uploads -C "$BACKEND" . 2>/dev/null
  rsync -a --exclude '.env' --exclude 'uploads/' --exclude 'venv/' --exclude '__pycache__/' --exclude 'tests/' "$SRC/backend/" "$BACKEND/"
  [ -x "$BACKEND/venv/bin/pip" ] || python3 -m venv "$BACKEND/venv"
  PIP="$BACKEND/venv/bin/pip"
  grep -vE "^(litellm|emergentintegrations)" "$BACKEND/requirements.txt" > /tmp/rox-req.txt
  $PIP install -q -r /tmp/rox-req.txt || echo "Some packages failed - see above"
  $PIP install -q "litellm==1.80.0" || $PIP install -q litellm
  $PIP install -q emergentintegrations==0.2.0 --no-deps --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/ || true
  systemctl restart "$SERVICE"
else
  echo; echo "!!  Booking system not updated: no Rox service/folder found. Re-run with SERVICE=name BACKEND=/path"
fi

say "Checking"
nginx -t >/dev/null 2>&1 && systemctl reload nginx || echo "nginx settings have a problem: run  sudo nginx -t"
CODE=skip
if [ -n "$PORT" ]; then
  for i in $(seq 1 20); do CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/api/taxi-services"); [ "$CODE" = 200 ] && break; sleep 3; done
fi
printf 'REPO=%q\nSRC=%q\nDOMAIN=%q\nWEBROOT=%q\nBACKEND=%q\nSERVICE=%q\nPORT=%q\n' "$REPO" "$SRC" "$DOMAIN" "$WEBROOT" "$BACKEND" "$SERVICE" "$PORT" > "$CONF"
echo "Website: updated   Booking system: $CODE   (settings saved in $CONF)"
[ "$CODE" = 200 ] && echo "SUCCESS - https://$DOMAIN is updated from GitHub"
[ "$CODE" != 200 ] && [ -n "$SERVICE" ] && journalctl -u "$SERVICE" -n 15 --no-pager
exit 0
