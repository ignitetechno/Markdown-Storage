#!/bin/bash
# Ignite health monitor - run by cron every 5 minutes (as root).
# Secrets are read from /etc/tg-bot.env (BOT_TOKEN, ALLOWED_CHAT_ID, SERVER_LABEL) - none are stored here.
set -u

ENV_FILE=${ENV_FILE:-/etc/tg-bot.env}
STATE_DIR=${STATE_DIR:-/var/lib/ignite-panel/monitor}
LOCK_FILE=${LOCK_FILE:-/var/lock/ignite-health-monitor.lock}

# shellcheck disable=SC1090
. "$ENV_FILE" 2>/dev/null || { echo "Cannot read $ENV_FILE" >&2; exit 1; }
[ -n "${BOT_TOKEN:-}" ] && [ -n "${ALLOWED_CHAT_ID:-}" ] || { echo "BOT_TOKEN / ALLOWED_CHAT_ID missing in $ENV_FILE" >&2; exit 1; }

SERVER_NAME=${SERVER_LABEL:-Server}
BACKEND_PORT=${BACKEND_PORT:-8585}
COOLDOWN=${COOLDOWN:-3600}       # seconds before the same alert is repeated
DISK_LIMIT=${DISK_LIMIT:-85}     # percent
RAM_LIMIT=${RAM_LIMIT:-85}       # percent
LOAD_LIMIT=${LOAD_LIMIT:-4.0}    # 1-minute load average

SUDO=""
[ "$(id -u)" -eq 0 ] || SUDO="sudo -n"

mkdir -p "$STATE_DIR"
exec 9>"$LOCK_FILE"
flock -n 9 || exit 0             # a previous run is still going

send_tg() {
  curl -s --max-time 15 -X POST "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
    -d chat_id="$ALLOWED_CHAT_ID" --data-urlencode text="$1" >/dev/null 2>&1 || true
}

# alert <key> <message>: sends at most once per COOLDOWN for the same key
alert() {
  local key=$1 msg=$2 f="$STATE_DIR/$1.last" now last=0
  now=$(date +%s)
  [ -f "$f" ] && last=$(cat "$f" 2>/dev/null || echo 0)
  if [ $((now - last)) -ge "$COOLDOWN" ]; then
    send_tg "$msg"
    echo "$now" > "$f"
  fi
}

# resolve <key> <message>: tells you once when a problem that was alerted has gone away
resolve() {
  local f="$STATE_DIR/$1.last"
  if [ -f "$f" ]; then
    send_tg "$2"
    rm -f "$f"
  fi
}

unit_exists() { [ "$(systemctl show -p LoadState --value "$1" 2>/dev/null)" = "loaded" ]; }
port_open()   { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# check_service <unit> <label>: restarts a dead service and reports the outcome
check_service() {
  local unit=$1 label=$2
  unit_exists "$unit" || return 0            # not installed yet (e.g. before the first deploy)
  if systemctl is-active --quiet "$unit"; then
    resolve "svc-$label" "✅ OK [$SERVER_NAME]: $label is running again."
    return 0
  fi
  $SUDO systemctl restart "$unit" 2>/dev/null
  sleep 3
  if systemctl is-active --quiet "$unit"; then
    send_tg "✅ RECOVERED [$SERVER_NAME]
$label was down and was restarted automatically."
    rm -f "$STATE_DIR/svc-$label.last"
  else
    alert "svc-$label" "🚨 CRITICAL [$SERVER_NAME]
$label is DOWN and the automatic restart FAILED.
Check: journalctl -u $unit -n 50"
  fi
}

check_service nginx.service      "Nginx"
check_service postgresql.service "PostgreSQL"
check_service spring-app.service "Spring Boot backend"
check_service cloudflared.service "Cloudflare tunnel"

# Backend running but not listening: give it two consecutive checks (~5-10 min) before restarting,
# because a slow start must not be restarted in a loop.
if unit_exists spring-app.service && systemctl is-active --quiet spring-app.service; then
  miss="$STATE_DIR/backend-port.miss"
  if port_open "$BACKEND_PORT"; then
    rm -f "$miss"
    resolve "backend-port" "✅ OK [$SERVER_NAME]: backend is answering on port $BACKEND_PORT again."
  else
    count=$(( $(cat "$miss" 2>/dev/null || echo 0) + 1 ))
    echo "$count" > "$miss"
    if [ "$count" -ge 2 ]; then
      $SUDO systemctl restart spring-app.service 2>/dev/null
      alert "backend-port" "🚨 ALERT [$SERVER_NAME]
Spring Boot is running but NOT answering on port $BACKEND_PORT. It was restarted automatically."
      rm -f "$miss"
    fi
  fi
fi

# Disk
disk=$(df / | awk 'NR==2 {gsub("%","",$5); print $5}')
if [ -n "$disk" ] && [ "$disk" -gt "$DISK_LIMIT" ]; then
  alert disk "💾 DISK WARNING [$SERVER_NAME]
Server storage is ${disk}% full (limit ${DISK_LIMIT}%)."
else
  resolve disk "✅ OK [$SERVER_NAME]: disk usage is back to normal (${disk}%)."
fi

# RAM (based on MemAvailable, so file cache is not counted as used)
ram=$(awk '/^MemTotal:/ {t=$2} /^MemAvailable:/ {a=$2} END {if (t>0) printf "%d", (t-a)*100/t}' /proc/meminfo)
if [ -n "$ram" ] && [ "$ram" -gt "$RAM_LIMIT" ]; then
  alert ram "🐢 SLOW ALERT [$SERVER_NAME]
High RAM usage: ${ram}% (limit ${RAM_LIMIT}%)."
else
  resolve ram "✅ OK [$SERVER_NAME]: RAM usage is back to normal (${ram}%)."
fi

# CPU load (1-minute average)
load=$(awk '{print $1}' /proc/loadavg)
if awk -v l="$load" -v lim="$LOAD_LIMIT" 'BEGIN {exit !(l > lim)}'; then
  alert load "🔥 HIGH CPU LOAD [$SERVER_NAME]
Server is running slow. Load average: ${load} (limit ${LOAD_LIMIT})."
else
  resolve load "✅ OK [$SERVER_NAME]: CPU load is back to normal (${load})."
fi

exit 0
