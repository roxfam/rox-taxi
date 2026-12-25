#!/usr/bin/env bash
# Rox Taxi one-command VPS fix: installs the ready-made website and (re)starts the booking system.
# Run:  curl -fsSL <this-url> | sudo bash
set -uo pipefail
PKG_URL="https://bahamas-taxi-tours.preview.emergentagent.com/downloads/roxtaxi-vps-build-58b7edeeee84.zip"
LOG=/root/roxtaxi-fix.log
exec > >(tee -a "$LOG") 2>&1
say() { echo; echo "==> $*"; }
fail() { echo; echo "XX  $*"; echo "Full log: $LOG"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Please run with sudo"
command -v nginx >/dev/null || fail "nginx not found on this server"

say "Installing helpers (unzip, rsync, python venv)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq unzip rsync curl python3-venv python3-pip >/dev/null 2>&1 || true

say "Downloading the ready-made build"
rm -rf /root/roxtaxi-pkg && mkdir -p /root/roxtaxi-pkg
curl -fsSL -o /root/roxtaxi-pkg/pkg.zip "$PKG_URL" || fail "Download failed"
unzip -q -o /root/roxtaxi-pkg/pkg.zip -d /root/roxtaxi-pkg || fail "Unzip failed"
[ -f /root/roxtaxi-pkg/site/index.html ] || fail "Package is incomplete"

say "Finding the website folder nginx uses for roxtaxi.com"
NGX=$(nginx -T 2>&1)
echo "$NGX" | grep -qiE "test failed|emerg" && { echo "nginx reports a settings problem:"; echo "$NGX" | grep -iE "emerg|failed" | head -5; }
WEBROOT="${WEBROOT:-}"
if [ -z "$WEBROOT" ]; then
  for r in $(echo "$NGX" | awk '$1=="root"{gsub(";","",$2); print $2}' | sort -u); do
    if [ -f "$r/robots.txt" ] && grep -qi "rox" "$r/robots.txt" 2>/dev/null; then WEBROOT="$r"; break; fi
  done
fi
if [ -z "$WEBROOT" ]; then
  # No matching root in nginx settings: look for the folder that holds the live Rox site files.
  WEBROOT=$(find / -xdev -name robots.txt -not -path "/root/roxtaxi-pkg/*" -not -path "*/node_modules/*" -not -path "/proc/*" 2>/dev/null \
    | xargs -r grep -li "Rox Taxi Service and Tours" 2>/dev/null | xargs -r -n1 dirname \
    | grep -vE "/public$|/src$|backup" | head -1)
fi
[ -n "$WEBROOT" ] || WEBROOT=$(echo "$NGX" | awk '$1=="root"{gsub(";","",$2); print $2; exit}')
if [ -z "$WEBROOT" ]; then
  echo "nginx 'root' and 'proxy_pass' lines found:"
  echo "$NGX" | grep -E "^\s*(root|proxy_pass|server_name|include)\b" | sort -u | head -20
  fail "Could not find the website folder. Re-run with:  curl -fsSL <url> | sudo WEBROOT=/path/to/folder bash"
fi
echo "Website folder: $WEBROOT"

say "Installing the website (old folder backed up first)"
BK="${WEBROOT%/}.backup-$(date +%Y%m%d-%H%M%S)"
cp -a "$WEBROOT" "$BK" && echo "Backup: $BK"
rsync -a --delete --exclude 'uploads/' /root/roxtaxi-pkg/site/ "$WEBROOT/"
rsync -a --ignore-existing /root/roxtaxi-pkg/site/uploads/ "$WEBROOT/uploads/" 2>/dev/null || true
chown -R www-data:www-data "$WEBROOT" 2>/dev/null || true
ls "$WEBROOT/index.html" >/dev/null && echo "index.html is in place"

say "Making sure every page opens (nginx try_files)"
CONF=$(nginx -T 2>/dev/null | awk '/^# configuration file /{f=$4; sub(":$","",f)} $1=="root" && index($0,"'"$WEBROOT"'"){print f; exit}')
echo "nginx site file: ${CONF:-unknown}"
if [ -n "$CONF" ] && [ -f "$CONF" ]; then
  cp -a "$CONF" "$CONF.bak-$(date +%Y%m%d-%H%M%S)"
  if grep -q "try_files" "$CONF"; then
    sed -i -E 's#try_files[^;]*\$uri[^;]*;#try_files $uri $uri/index.html $uri/ /index.html;#' "$CONF"
  else
    sed -i -E "0,/^[[:space:]]*root[[:space:]]+[^;]+;/s##&\n    location / { try_files \$uri \$uri/index.html \$uri/ /index.html; }#" "$CONF"
  fi
  grep -q "index index.html" "$CONF" || sed -i -E "0,/^[[:space:]]*root[[:space:]]+[^;]+;/s##&\n    index index.html;#" "$CONF"
  if nginx -t >/dev/null 2>&1; then echo "nginx settings OK"; else
    echo "nginx did not accept the change - restoring your original settings"
    cp -a "$(ls -t "$CONF".bak-* | head -1)" "$CONF"
  fi
fi
PORT=$(nginx -T 2>/dev/null | grep -oE 'proxy_pass[[:space:]]+http://(127\.0\.0\.1|localhost):[0-9]+' | head -1 | grep -oE '[0-9]+$')
PORT=${PORT:-8001}
echo "Booking system port (from nginx): $PORT"
systemctl reload nginx

say "Finding the booking system (backend) folder"
BACKEND="${BACKEND:-}"
for f in $([ -z "$BACKEND" ] && find / -xdev -name server.py -not -path "/root/roxtaxi-pkg/*" -not -path "*/node_modules/*" -not -path "*/venv/*" -not -path "*/site-packages/*" -not -path "/proc/*" 2>/dev/null); do
  d=$(dirname "$f"); if [ -f "$d/.env" ] && grep -q "MONGO_URL" "$d/.env"; then BACKEND="$d"; break; fi
done
if [ -z "$BACKEND" ]; then
  echo "No existing backend with a .env file was found."
  echo "Website is installed, but bookings need your backend .env (MONGO_URL, DB_NAME, keys)."
  fail "Re-run with your backend folder:  curl -fsSL <url> | sudo BACKEND=/path/to/backend bash"
fi
echo "Backend folder: $BACKEND"

say "Checking the database"
if grep -qE "MONGO_URL=.*(localhost|127\.0\.0\.1)" "$BACKEND/.env"; then
  systemctl start mongod 2>/dev/null || systemctl start mongodb 2>/dev/null || true
  systemctl is-active mongod 2>/dev/null || systemctl is-active mongodb 2>/dev/null || echo "WARNING: local MongoDB is not running"
fi

say "Updating the backend code (your .env and uploads are kept)"
cp -a "$BACKEND" "${BACKEND%/}.backup-$(date +%Y%m%d-%H%M%S)"
rsync -a --exclude '.env' --exclude 'uploads/' --exclude 'venv/' /root/roxtaxi-pkg/backend/ "$BACKEND/"

say "Installing backend packages (this can take a few minutes)"
[ -x "$BACKEND/venv/bin/python" ] || python3 -m venv "$BACKEND/venv"
"$BACKEND/venv/bin/pip" install -q --upgrade pip >/dev/null 2>&1
"$BACKEND/venv/bin/pip" install -q -r "$BACKEND/requirements.txt" --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/ \
  || echo "Some packages failed - see log; trying to start anyway"

say "Stopping any old copy of the backend"
for s in $(systemctl list-units --type=service --all --no-legend 2>/dev/null | awk '{print $1}' | grep -iE "rox|taxi" | grep -v roxtaxi-backend); do
  echo "Stopping old service $s"; systemctl stop "$s"; systemctl disable "$s" 2>/dev/null
done
fuser -k "$PORT/tcp" 2>/dev/null || true

say "Starting the booking system as a service (auto-restarts on reboot)"
cat > /etc/systemd/system/roxtaxi-backend.service <<UNIT
[Unit]
Description=Rox Taxi booking system
After=network.target

[Service]
WorkingDirectory=$BACKEND
ExecStart=$BACKEND/venv/bin/uvicorn server:app --host 127.0.0.1 --port $PORT --workers 2
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now roxtaxi-backend >/dev/null 2>&1
systemctl restart roxtaxi-backend

say "Setting up automatic jobs (reminders, quote expiry, review requests, blasts)"
SECRET=$(grep -E '^WEBHOOK_CRON_SECRET=' "$BACKEND/.env" | head -1 | cut -d= -f2- | tr -d '"' | tr -d "'")
if [ -z "$SECRET" ]; then
  SECRET=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  printf '\nWEBHOOK_CRON_SECRET="%s"\n' "$SECRET" >> "$BACKEND/.env"
  echo "Created a private key for automatic jobs in $BACKEND/.env"
  systemctl restart roxtaxi-backend
fi
J() { echo "$1 root curl -s -m 110 -o /dev/null -X POST -H \"Authorization: Bearer $SECRET\" http://127.0.0.1:$PORT/api/cron/$2"; }
{
  echo "CRON_TZ=UTC"
  echo "SHELL=/bin/sh"
  J "*/30 * * * *" send-holiday-flyer
  J "0 * * * *" sync-google-reviews
  J "*/5 * * * *" send-tip-bump-sms
  J "0 9 * * 1" send-weekly-report
  J "15 * * * *" check-delivery-alerts
  J "30 * * * *" flush-owner-sms-digest
  J "*/10 * * * *" send-checkout-nudges
  J "0 * * * *" send-balance-reminders
  J "*/15 12 * * *" send-beach-team-dayof
  J "30 11 * * *" send-ship-reminder
  J "0 11 * * *" sync-cruise-ships
  J "20 * * * *" send-unpaid-invoice-reminders
  J "*/30 * * * *" send-quote-expiry-reminders
  J "10,40 * * * *" send-review-followups
  J "*/10 * * * *" purge-old-quotes
  J "5,35 * * * *" send-quote-followup-reminders
} > /etc/cron.d/roxtaxi
chmod 600 /etc/cron.d/roxtaxi
systemctl restart cron 2>/dev/null || true
echo "16 automatic jobs scheduled"

say "Checking"
CODE=000
for i in $(seq 1 20); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$PORT/api/taxi-services")
  [ "$CODE" = 200 ] && break; sleep 3
done
WEB=$(curl -s -o /dev/null -w "%{http_code}" -H "Host: roxtaxi.com" http://127.0.0.1/ -k)
echo "Booking system: $CODE   Website: $WEB"
if [ "$CODE" = 200 ]; then
  echo; echo "SUCCESS - open https://roxtaxi.com"
else
  echo; echo "The website is installed but the booking system did not start. Last error lines:"
  journalctl -u roxtaxi-backend -n 25 --no-pager
  echo "Copy everything above (no passwords) and send it to the Rox Taxi builder."
fi
