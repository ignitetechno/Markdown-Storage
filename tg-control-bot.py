import html
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime

import telebot
from telebot.types import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup

# ---------------------------------------------------------------- config
BOT_TOKEN = os.environ["BOT_TOKEN"]
ALLOWED_CHAT_ID = int(os.environ["ALLOWED_CHAT_ID"])
LABEL = os.environ.get("SERVER_LABEL", "IGNITE LIMS")
SHELL_ENABLED = os.environ.get("ENABLE_SHELL", "0") == "1"

BACKUP_DIR = "/var/backups/lims"
DB_NAME = os.environ.get("DB_NAME", "lims_prod")
SERVICE_APP = "spring-app.service"
API_PORT = int(os.environ.get("API_PORT", "8585"))
APP_PORT = int(os.environ.get("APP_PORT", "4200"))       # frontend served by nginx
PANEL_PORT = int(os.environ.get("PANEL_PORT", "9090"))   # Ignite panel
BACKUP_RETENTION_DAYS = int(os.environ.get("BACKUP_RETENTION_DAYS", "14"))
BACKUP_HOUR = int(os.environ.get("BACKUP_HOUR", "2"))    # daily auto-backup hour (server time)
QUICK_MAX_SECONDS = int(os.environ.get("QUICK_TUNNEL_MAX_SECONDS", "3600"))

CF_NAMED_UNIT = "cloudflared.service"
CF_QUICK_PREFIX = "cf-quick-"
STATE_PATH = os.path.join(BACKUP_DIR, ".bot-state.json")

bot = telebot.TeleBot(BOT_TOKEN)

try:
    commands = [
        BotCommand("menu", "Open Control Dashboard"),
        BotCommand("status", "Quick Server Health Report"),
        BotCommand("backup", "Instant PostgreSQL Backup"),
        BotCommand("cf_token", "Connect Cloudflare tunnel (/cf_token TOKEN)"),
        BotCommand("unban", "Unban an IP from Fail2Ban (/unban IP)"),
    ]
    if SHELL_ENABLED:
        commands += [
            BotCommand("install", "Install Ubuntu package (/install pkg)"),
            BotCommand("sh", "Run custom shell command (/sh cmd)"),
        ]
    bot.set_my_commands(commands)
except Exception as e:
    print(f"Could not set commands: {e}")

LINE = "━━━━━━━━━━━━━━━━━━"


# ---------------------------------------------------------------- helpers
def is_auth(chat_id):
    return chat_id == ALLOWED_CHAT_ID


def run_cmd(cmd, timeout=60):
    """Run a shell command, return HTML-escaped combined output."""
    try:
        r = subprocess.run(cmd, shell=True, executable="/bin/bash",
                           capture_output=True, text=True, timeout=timeout)
        out = ((r.stdout or "") + (r.stderr or "")).strip() or "Done (No output)"
    except subprocess.TimeoutExpired:
        return "Error: Command timed out."
    except Exception as e:
        return f"Error: {e}"
    return html.escape(out[-3300:])


def capture(args, timeout=20):
    """Run a command WITHOUT a shell; return combined output (plain text)."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return ((r.stdout or "") + (r.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return "Error: Command timed out."
    except Exception as e:
        return f"Error: {e}"


def pre(text):
    return f"<pre>{text}</pre>"


def now():
    return datetime.now().strftime("%d %b %Y, %H:%M:%S")


def safe_edit(text, chat_id, msg_id, kb=None):
    try:
        bot.edit_message_text(text, chat_id, msg_id, parse_mode="HTML", reply_markup=kb)
    except telebot.apihelper.ApiTelegramException as e:
        if "message is not modified" not in str(e):
            raise


def unit_state(name):
    """active / inactive / failed ... or 'missing' when the unit does not exist."""
    out = capture(["systemctl", "show", "-p", "LoadState", "-p", "ActiveState", name], 5)
    props = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if props.get("LoadState") == "not-found":
        return "missing"
    return props.get("ActiveState", "unknown")


def service_ok(name):
    return unit_state(name) == "active"


def port_ok(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except Exception:
        return False


def dot(ok):
    return "🟢" if ok else "🔴"


def bar(pct, n=10):
    filled = max(0, min(n, round(pct / 100 * n)))
    return "▰" * filled + "▱" * (n - filled)


def ram_info():
    info = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":")
            info[k] = int(v.split()[0])
    total = info["MemTotal"] / 1024 / 1024
    used = (info["MemTotal"] - info["MemAvailable"]) / 1024 / 1024
    return used, total


def uptime_text():
    with open("/proc/uptime") as f:
        s = int(float(f.read().split()[0]))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    return f"{d}d {h}h {m}m" if d else f"{h}h {m}m"


# ---------------------------------------------------------------- persistent bot state
def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(st):
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, STATE_PATH)
    except Exception as e:
        print(f"Could not save state: {e}")


# ---------------------------------------------------------------- Cloudflare tunnel
CF_TOKEN_RE = re.compile(r"^[A-Za-z0-9_=+/.\-]{30,2000}$")
CF_URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
quick_started = {}   # unit -> start timestamp (only known for tunnels started by this bot process)


def cf_installed():
    return shutil.which("cloudflared") is not None


def cf_quick_units():
    out = capture(["systemctl", "list-units", f"{CF_QUICK_PREFIX}*.service",
                   "--state=active", "--no-legend", "--plain"], 10)
    units = []
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0].startswith(CF_QUICK_PREFIX):
            units.append(parts[0])
    return units


def cf_quick_url(unit):
    out = capture(["sudo", "journalctl", "-u", unit, "-n", "150", "--no-pager", "-o", "cat"], 15)
    found = CF_URL_RE.findall(out)
    return found[-1] if found else None


def cf_stop_quick():
    units = cf_quick_units()
    for u in units:
        capture(["sudo", "systemctl", "stop", u], 20)
    return len(units)


def cf_start_quick(port):
    """Start a temporary trycloudflare.com tunnel to 127.0.0.1:<port>. Returns (url, unit, error)."""
    cf_stop_quick()
    binary = shutil.which("cloudflared")
    if not binary:
        return None, None, "cloudflared is not installed"
    unit = f"{CF_QUICK_PREFIX}{int(time.time())}"
    out = capture(["sudo", "systemd-run", f"--unit={unit}", "--collect",
                   "--property=Restart=no", f"--property=RuntimeMaxSec={QUICK_MAX_SECONDS}",
                   binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{int(port)}"], 30)
    if "Running as unit" not in out:
        return None, None, out[-500:] or "systemd-run failed"
    quick_started[unit] = time.time()
    for _ in range(20):                       # wait up to ~40 s for the URL to appear
        time.sleep(2)
        if not service_ok(unit + ".service"):
            return None, unit, "Tunnel process exited - " + capture(
                ["sudo", "journalctl", "-u", unit, "-n", "5", "--no-pager", "-o", "cat"], 10)[-400:]
        url = cf_quick_url(unit)
        if url:
            return url, unit, None
    return None, unit, "Timed out waiting for the tunnel URL (check Quick logs)"


def cf_status_text():
    lines = ["<b>☁️ Cloudflare Tunnel</b>", LINE]
    if not cf_installed():
        lines += ["⚪ <b>cloudflared</b> is not installed",
                  "",
                  "Tap <b>Install cloudflared</b>, then connect a tunnel or start a quick one."]
        return "\n".join(lines)

    ver = (capture(["cloudflared", "--version"], 10).splitlines() or ["?"])[0]
    lines.append(f"✅ <code>{html.escape(ver[:60])}</code>")

    named = unit_state(CF_NAMED_UNIT)
    if named == "missing":
        lines.append("⚪ Named tunnel: not configured")
    elif named == "active":
        lines.append("🟢 Named tunnel: connected (your own domain)")
    else:
        lines.append(f"🔴 Named tunnel: {html.escape(named)}")

    quick = cf_quick_units()
    if quick:
        url = cf_quick_url(quick[0])
        started = quick_started.get(quick[0])
        left = ""
        if started:
            mins = max(0, int((started + QUICK_MAX_SECONDS - time.time()) / 60))
            left = f" · auto-stops in ~{mins} min"
        lines.append(f"🟢 Quick tunnel: <code>{html.escape(url)}</code>{left}" if url
                     else "🟡 Quick tunnel: starting...")
    else:
        lines.append("⚪ Quick tunnel: off")
    lines += [LINE, f"🕒 <i>{now()}</i>"]
    return "\n".join(lines)


CF_HELP = (
    "<b>ℹ️ Connect your own domain (named tunnel)</b>\n"
    f"{LINE}\n"
    "1. Cloudflare dashboard → <b>Zero Trust → Networks → Tunnels</b> → Create a tunnel (Cloudflared).\n"
    "2. Copy the <b>token</b> shown in the install command (the long text after <code>--token</code>).\n"
    "3. Send it here: <code>/cf_token YOUR_TOKEN</code> (the bot deletes your message right away).\n"
    f"4. In Cloudflare add a <b>Public hostname</b> → service <code>http://localhost:{APP_PORT}</code> "
    f"(app) or <code>http://localhost:{PANEL_PORT}</code> (panel).\n\n"
    "<b>Quick tunnel</b> needs no account: you get a random <code>trycloudflare.com</code> link that "
    f"stops automatically after {QUICK_MAX_SECONDS // 60} minutes.\n\n"
    "⚠️ Anyone with the link can open the page. Do not expose the panel unless you must."
)

CF_INSTALL_CMD = (
    "set -e; "
    "case \"$(dpkg --print-architecture)\" in amd64|arm64) ARCH=$(dpkg --print-architecture);; "
    "*) echo 'Unsupported CPU architecture'; exit 1;; esac; "
    "T=$(mktemp --suffix=.deb); "
    "curl -fsSL --max-time 180 -o \"$T\" "
    "\"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${ARCH}.deb\"; "
    "sudo dpkg -i \"$T\"; rm -f \"$T\"; cloudflared --version"
)


# ---------------------------------------------------------------- backups
def make_backup():
    """Create a gzip'd pg_dump. Returns (path, None) or (None, error)."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    fp = f"{BACKUP_DIR}/{DB_NAME}_{ts}.sql.gz"
    try:
        res = subprocess.run(
            f"set -o pipefail; sudo -u postgres pg_dump {DB_NAME} | gzip > '{fp}'",
            shell=True, executable="/bin/bash", capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        if os.path.exists(fp):
            os.remove(fp)
        return None, "Backup timed out."
    if res.returncode != 0 or not os.path.exists(fp) or os.path.getsize(fp) == 0:
        if os.path.exists(fp):
            os.remove(fp)
        return None, (res.stderr or "unknown error").strip()
    return fp, None


def send_backup(chat_id, fp, prefix="✅ Backup Ready"):
    size_mb = os.path.getsize(fp) / 1024 / 1024
    if size_mb > 49:
        bot.send_message(chat_id, f"{prefix}: saved on server ({size_mb:.1f} MB, too large for Telegram)\n<code>{html.escape(fp)}</code>",
                         parse_mode="HTML")
        return
    with open(fp, "rb") as f:
        bot.send_document(chat_id, f, caption=f"{prefix}: {os.path.basename(fp)} ({size_mb:.1f} MB)")


def trigger_backup(chat_id):
    bot.send_message(chat_id, f"⏳ Creating PostgreSQL backup (<code>{html.escape(DB_NAME)}</code>)...", parse_mode="HTML")
    fp, err = make_backup()
    if err:
        bot.send_message(chat_id, f"❌ <b>Backup Failed</b>\n{pre(html.escape(err[-3000:]))}", parse_mode="HTML")
        return
    send_backup(chat_id, fp)


def list_backups():
    files = []
    try:
        for name in os.listdir(BACKUP_DIR):
            if name.startswith(f"{DB_NAME}_") and name.endswith(".sql.gz"):
                p = os.path.join(BACKUP_DIR, name)
                st = os.stat(p)
                files.append((st.st_mtime, st.st_size, name))
    except OSError:
        pass
    return sorted(files, reverse=True)


def clean_old_backups(days=None):
    days = BACKUP_RETENTION_DAYS if days is None else days
    cutoff = time.time() - days * 86400
    count, freed = 0, 0
    for mtime, size, name in list_backups():
        if mtime < cutoff:
            try:
                os.remove(os.path.join(BACKUP_DIR, name))
                count += 1
                freed += size
            except OSError:
                pass
    return count, freed / 1024 / 1024


def backups_text():
    files = list_backups()
    total = sum(s for _, s, _ in files) / 1024 / 1024
    auto = load_state().get("auto_backup", False)
    return (
        "<b>💾 Backups</b>\n"
        f"{LINE}\n"
        f"📦 {len(files)} backup(s) · {total:.1f} MB in <code>{html.escape(BACKUP_DIR)}</code>\n"
        f"⏰ Daily auto-backup: {'🟢 ON' if auto else '⚪ OFF'} (at {BACKUP_HOUR:02d}:00, keeps {BACKUP_RETENTION_DAYS} days)\n\n"
        "Choose an action 👇"
    )


def scheduler_loop():
    """Runs once a day after BACKUP_HOUR when auto-backup is enabled."""
    while True:
        try:
            st = load_state()
            t = datetime.now()
            today = t.strftime("%Y-%m-%d")
            if st.get("auto_backup") and t.hour >= BACKUP_HOUR and st.get("last_auto") != today:
                st["last_auto"] = today
                save_state(st)
                fp, err = make_backup()
                if err:
                    bot.send_message(ALLOWED_CHAT_ID, f"❌ <b>{html.escape(LABEL)}</b>: daily backup FAILED\n"
                                     f"{pre(html.escape(err[-1500:]))}", parse_mode="HTML")
                else:
                    send_backup(ALLOWED_CHAT_ID, fp, prefix="⏰ Daily backup")
                    removed, freed = clean_old_backups()
                    if removed:
                        bot.send_message(ALLOWED_CHAT_ID, f"🧹 Removed {removed} old backup(s), freed {freed:.1f} MB.")
        except Exception as e:
            print(f"scheduler error: {e}")
        time.sleep(60)


# ---------------------------------------------------------------- live dashboard
def dashboard_text():
    try:
        used, total = ram_info()
        ram_pct = used / total * 100
        du = shutil.disk_usage("/")
        disk_pct = du.used / du.total * 100
        load1, load5, load15 = os.getloadavg()
        stats = (
            f"🧠 <b>RAM</b>   <code>{bar(ram_pct)}</code> {ram_pct:.0f}%\n"
            f"      <i>{used:.1f} / {total:.1f} GB</i>\n"
            f"💽 <b>Disk</b>  <code>{bar(disk_pct)}</code> {disk_pct:.0f}%\n"
            f"      <i>{du.used / 1024**3:.0f} / {du.total / 1024**3:.0f} GB</i>\n"
            f"⚙️ <b>Load</b>  {load1:.2f} · {load5:.2f} · {load15:.2f}\n"
            f"⏱ <b>Uptime</b> {uptime_text()}"
        )
    except Exception as e:
        stats = f"Stats unavailable: {html.escape(str(e))}"

    cf_line = ""
    if cf_installed():
        named = unit_state(CF_NAMED_UNIT)
        named_txt = "⚪ named" if named == "missing" else f"{dot(named == 'active')} named"
        cf_line = f"☁️ Cloudflare  {named_txt}  {dot(bool(cf_quick_units()))} quick\n"

    return (
        f"🖥️ <b>{html.escape(LABEL.upper())} · Server Control</b>\n"
        f"{LINE}\n"
        f"{dot(service_ok('nginx'))} Nginx        {dot(service_ok('postgresql'))} PostgreSQL\n"
        f"{dot(service_ok(SERVICE_APP))} Backend     {dot(port_ok(API_PORT))} API :{API_PORT}\n"
        f"{cf_line}"
        f"{LINE}\n"
        f"{stats}\n"
        f"{LINE}\n"
        f"🕒 <i>Updated {now()}</i>"
    )


# ---------------------------------------------------------------- actions
# action -> (title, command, back-category)
SIMPLE_ACTIONS = {
    "act_ports": ("🔌 Listening Ports",
                  "sudo ss -tulnp | awk '{print $1, $5, $7}' | head -n 40", "cat_mon"),
    "act_top": ("📈 Top Processes",
                "ps -eo pid,comm,%cpu,%mem --sort=-%mem | head -n 7", "cat_mon"),
    "act_uptime": ("⏱️ Uptime & Load",
                   "uptime -p; uptime | awk -F'load average:' '{print \"Load Average:\" $2}'", "cat_mon"),
    "act_du": ("📁 Disk Usage (top folders)",
               "sudo du -xh --max-depth=1 / 2>/dev/null | sort -rh | head -n 12", "cat_mon"),
    "act_net": ("🌐 Network & Speed",
                "echo \"Public IP: $(curl -s --max-time 5 ifconfig.me)\"; "
                "echo \"Local IP: $(hostname -I | awk '{print $1}')\"; "
                "curl -s --max-time 10 -w 'Latency: %{time_connect}s | Speed: %{speed_download} B/s' "
                "-o /dev/null https://cloudflare.com", "cat_mon"),
    "act_dbsize": ("🗄️ PostgreSQL Info",
                   f"sudo -u postgres psql -t -A -c \"SELECT 'DB Size: ' || pg_size_pretty(pg_database_size('{DB_NAME}'));\"; "
                   f"sudo -u postgres psql -t -A -c \"SELECT 'Active Connections: ' || count(*) FROM pg_stat_activity WHERE datname='{DB_NAME}';\"",
                   "cat_db"),
    "act_dbq": ("🐢 Active DB Queries",
                f"OUT=$(sudo -u postgres psql -d {DB_NAME} -t -A -F ' | ' -c \"SELECT pid, state, "
                f"date_trunc('second', now()-query_start) AS running, left(query, 60) FROM pg_stat_activity "
                f"WHERE datname='{DB_NAME}' AND state <> 'idle' AND pid <> pg_backend_pid() "
                f"ORDER BY query_start LIMIT 10;\" 2>&1); echo \"${{OUT:-No active queries}}\"", "cat_db"),
    "act_logs": ("📄 Backend Logs",
                 f"if ls /var/log/lims/backend*.log >/dev/null 2>&1; then "
                 f"tail -n 20 /var/log/lims/backend.log /var/log/lims/backend-error.log 2>/dev/null; "
                 f"else sudo journalctl -u {SERVICE_APP} -n 20 --no-pager; fi", "cat_app"),
    "act_be_err": ("🔍 Backend Errors",
                   f"OUT=$(sudo journalctl -u {SERVICE_APP} -n 500 --no-pager | grep -E 'ERROR|Exception' | tail -n 15 | cut -c1-220); "
                   f"echo \"${{OUT:-No recent errors}}\"", "cat_app"),
    "act_git": ("🤖 GitHub Runner",
                "systemctl list-units --type=service | grep actions.runner | awk '{print $1, $3, $4}' "
                "|| echo 'Runner service not found'", "cat_app"),
    "act_env": ("⚙️ Backend .env (values masked)",
                "if sudo -n test -f /var/www/backend/.env; then "
                "sudo -n grep -v '^\\s*#' /var/www/backend/.env | sed -E 's/=.*/=********/'; "
                "else echo '.env not found'; fi", "cat_app"),
    "act_ngx_test": ("✅ Nginx Config Test", "sudo nginx -t 2>&1", "cat_ngx"),
    "act_ngx_logs": ("📄 Nginx Error Logs",
                     "sudo tail -n 20 /var/log/nginx/error.log 2>/dev/null || echo 'No Nginx error logs'",
                     "cat_ngx"),
    "act_banned": ("🚫 Fail2Ban SSH Status", "sudo fail2ban-client status sshd 2>&1", "cat_sec"),
    "act_ssh_fail": ("🔑 Failed SSH Logins",
                     "OUT=$(sudo journalctl -u ssh -u sshd --no-pager 2>/dev/null | grep -i 'Failed password' | tail -n 10); "
                     "echo \"${OUT:-No failed SSH attempts}\"", "cat_sec"),
    "act_ufw": ("🧱 Firewall (UFW)", "sudo ufw status verbose 2>&1", "cat_sec"),
    "act_updates": ("📦 Available Updates",
                    "OUT=$(apt list --upgradable 2>/dev/null | tail -n +2 | head -n 15); "
                    "echo \"${OUT:-System is up to date}\"", "cat_sec"),
    "act_clean": ("🧹 Cleanup",
                  "sudo journalctl --vacuum-time=7d 2>&1 | tail -n 2; "
                  "sudo DEBIAN_FRONTEND=noninteractive apt-get autoremove -y 2>&1 | tail -n 3; "
                  "df -h / | awk 'NR==2 {print \"Free Disk: \" $4}'", "cat_sec"),
    "act_cf_logs": ("📄 Named Tunnel Logs",
                    f"sudo journalctl -u {CF_NAMED_UNIT} -n 25 --no-pager -o cat 2>&1 | cut -c1-220", "cat_cf"),
}

RESTART_ACTIONS = {
    "act_rst_pg": ("PostgreSQL", "sudo systemctl restart postgresql && systemctl is-active postgresql", "cat_db"),
    "act_rst_app": ("Backend (Spring Boot)",
                    f"sudo systemctl restart {SERVICE_APP} && sleep 2 && systemctl is-active {SERVICE_APP}", "cat_app"),
    "act_rst_ngx": ("Nginx", "sudo systemctl restart nginx && systemctl is-active nginx", "cat_ngx"),
    "act_rst_cf": ("Cloudflare Tunnel",
                   f"sudo systemctl restart {CF_NAMED_UNIT} && sleep 3 && systemctl is-active {CF_NAMED_UNIT}", "cat_cf"),
}

CATEGORIES = {
    "cat_mon": ("📊 Monitoring & System", "Live health, ports, processes, disk and network"),
    "cat_db": ("🗄️ Database · PostgreSQL", "Size, connections, slow queries and restart"),
    "cat_app": ("🚀 Application & CI/CD", "Backend logs and errors, runner and configuration"),
    "cat_ngx": ("🌐 Nginx Web Server", "Config test, error logs and restart"),
    "cat_sec": ("🛡️ Security & OS", "Bans, SSH attempts, firewall, updates and cleanup"),
    "cat_pwr": ("⚠️ Power Controls", "Reboot or shut down — use with care"),
}


# ---------------------------------------------------------------- keyboards
def _kb(rows):
    kb = InlineKeyboardMarkup()
    for row in rows:
        kb.row(*[InlineKeyboardButton(t, callback_data=d) for t, d in row])
    return kb


HOME = ("🏠 Main Menu", "menu_main")

KEYBOARD_ROWS = {
    "cat_mon": [[("📋 Full Status", "menu_main"), ("🔌 Ports", "act_ports")],
                [("📈 Top CPU/RAM", "act_top"), ("⏱️ Uptime & Load", "act_uptime")],
                [("📁 Disk Usage", "act_du"), ("🌐 IP & Speedtest", "act_net")],
                [HOME]],
    "cat_db": [[("📊 DB Size & Connections", "act_dbsize")],
               [("🐢 Active Queries", "act_dbq")],
               [("🔄 Restart PostgreSQL", "rst_ask:act_rst_pg")],
               [HOME]],
    "cat_app": [[("📄 Backend Logs", "act_logs"), ("🔍 Errors Only", "act_be_err")],
                [("🤖 GitHub Runner", "act_git"), ("⚙️ View .env (masked)", "act_env")],
                [("🔄 Restart Backend", "rst_ask:act_rst_app")],
                [HOME]],
    "cat_ngx": [[("✅ Test Config", "act_ngx_test"), ("📄 Error Logs", "act_ngx_logs")],
                [("🔄 Restart Nginx", "rst_ask:act_rst_ngx")],
                [HOME]],
    "cat_sec": [[("🚫 Banned IPs", "act_banned"), ("🔑 Failed SSH", "act_ssh_fail")],
                [("🧱 Firewall", "act_ufw"), ("📦 OS Updates", "act_updates")],
                [("🧹 Clean Logs", "act_clean")],
                [HOME]],
    "cat_pwr": [[("🔄 Reboot Server", "ask_reboot")],
                [("🔌 Power Off Server", "ask_poweroff")],
                [HOME]],
}


def cf_rows():
    if not cf_installed():
        return [[("📥 Install cloudflared", "cf_inst_ask")],
                [("ℹ️ How to connect", "cf_help")],
                [("🔄 Refresh", "cat_cf"), HOME]]
    return [
        [(f"⚡ Quick: App :{APP_PORT}", f"cf_quick:{APP_PORT}"),
         (f"🛠 Quick: Panel :{PANEL_PORT}", f"cf_ask:{PANEL_PORT}")],
        [("⏹ Stop Quick Tunnel", "cf_quick_stop"), ("📄 Quick Logs", "cf_qlogs")],
        [("🔄 Restart Named", "rst_ask:act_rst_cf"), ("📄 Named Logs", "act_cf_logs")],
        [("ℹ️ How to connect", "cf_help"), ("🗑 Remove Named", "cf_rm_ask")],
        [("🔄 Refresh", "cat_cf"), HOME],
    ]


def backups_rows():
    auto = load_state().get("auto_backup", False)
    return [
        [("💾 Backup Now & Send", "act_backup")],
        [("📋 List Backups", "bk_list"), (f"🧹 Delete >{BACKUP_RETENTION_DAYS}d", "bk_clean_ask")],
        [(f"⏰ Auto Daily: {'ON ✅' if auto else 'OFF'}", "bk_auto")],
        [HOME],
    ]


def category_kb(cat):
    if cat == "cat_cf":
        return _kb(cf_rows())
    if cat == "cat_bak":
        return _kb(backups_rows())
    return _kb(KEYBOARD_ROWS[cat])


def category_text(cat):
    if cat == "cat_cf":
        return cf_status_text()
    if cat == "cat_bak":
        return backups_text()
    title, sub = CATEGORIES[cat]
    return f"<b>{html.escape(title)}</b>\n{LINE}\n<i>{html.escape(sub)}</i>\n\nChoose an action 👇"


def main_menu_kb():
    return _kb([
        [("🔄 Refresh", "menu_main")],
        [("📊 Monitoring", "cat_mon"), ("🗄️ Database", "cat_db")],
        [("🚀 App & CI/CD", "cat_app"), ("🌐 Nginx", "cat_ngx")],
        [("☁️ Cloudflare", "cat_cf"), ("💾 Backups", "cat_bak")],
        [("🛡️ Security & OS", "cat_sec"), ("⚠️ Power", "cat_pwr")],
    ])


def result_kb(refresh_cb, back_cb):
    return _kb([[("🔄 Refresh", refresh_cb)],
                [("🔙 Back", back_cb), HOME]])


def back_only_kb(back_cb):
    return _kb([[("🔙 Back", back_cb), HOME]])


def confirm_kb(yes_text, yes_cb, cancel_cb):
    return _kb([[(yes_text, yes_cb), ("❌ Cancel", cancel_cb)]])


def result_text(title, body):
    return f"<b>{html.escape(title)}</b>\n{LINE}\n{pre(body)}\n🕒 <i>{now()}</i>"


# ---------------------------------------------------------------- commands
@bot.message_handler(commands=["start", "help", "menu", "status"])
def show_dashboard(message):
    if not is_auth(message.chat.id):
        return
    bot.send_message(message.chat.id, dashboard_text(), parse_mode="HTML", reply_markup=main_menu_kb())


@bot.message_handler(commands=["backup"])
def cmd_backup(message):
    if not is_auth(message.chat.id):
        return
    trigger_backup(message.chat.id)


@bot.message_handler(commands=["cf_token"])
def cmd_cf_token(message):
    if not is_auth(message.chat.id):
        return
    chat = message.chat.id
    try:                                   # remove the message that contains the secret
        bot.delete_message(chat, message.message_id)
    except Exception:
        pass
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.send_message(chat, "Usage: <code>/cf_token YOUR_TUNNEL_TOKEN</code>\nTap ☁️ Cloudflare → How to connect.",
                         parse_mode="HTML")
        return
    token = parts[1].strip()
    if not CF_TOKEN_RE.match(token):
        bot.send_message(chat, "❌ That does not look like a Cloudflare tunnel token.")
        return
    if not cf_installed():
        bot.send_message(chat, "❌ cloudflared is not installed. Open ☁️ Cloudflare → Install first.")
        return
    bot.send_message(chat, "⏳ Connecting the tunnel...")
    capture(["sudo", "cloudflared", "service", "uninstall"], 60)         # ignore 'not installed'
    out = capture(["sudo", "cloudflared", "service", "install", token], 90).replace(token, "***")
    time.sleep(4)
    state = unit_state(CF_NAMED_UNIT)
    icon = "✅" if state == "active" else "❌"
    bot.send_message(chat, f"{icon} Tunnel service: <b>{html.escape(state)}</b>\n{pre(html.escape(out[-600:]))}\n"
                     "Now add a Public hostname in the Cloudflare dashboard.", parse_mode="HTML",
                     reply_markup=back_only_kb("cat_cf"))


@bot.message_handler(commands=["unban"])
def cmd_unban(message):
    if not is_auth(message.chat.id):
        return
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "Usage: <code>/unban 203.0.113.10</code>", parse_mode="HTML")
        return
    try:
        ip = str(ipaddress.ip_address(parts[1]))
    except ValueError:
        bot.reply_to(message, "Invalid IP address.")
        return
    out = capture(["sudo", "fail2ban-client", "set", "sshd", "unbanip", ip], 20)
    bot.reply_to(message, f"🔓 Unban <code>{html.escape(ip)}</code>:\n{pre(html.escape(out[-500:]))}", parse_mode="HTML")


PKG_RE = re.compile(r"^[a-z0-9][a-z0-9+.\-]*$")


@bot.message_handler(commands=["install"])
def install_package(message):
    if not is_auth(message.chat.id):
        return
    if not SHELL_ENABLED:
        bot.reply_to(message, "🔒 /install is disabled. Enable it in the panel's Telegram setup (ENABLE_SHELL).")
        return
    parts = message.text.split()
    if len(parts) < 2:
        bot.reply_to(message, "Usage: <code>/install package_name</code>", parse_mode="HTML")
        return
    pkg = parts[1].lower()
    if not PKG_RE.match(pkg):
        bot.reply_to(message, "Invalid package name.")
        return

    bot.reply_to(message, f"⏳ Installing <b>{html.escape(pkg)}</b>...", parse_mode="HTML")
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}
    try:
        subprocess.run(["sudo", "-E", "apt-get", "update"], env=env, capture_output=True, text=True, timeout=300)
        res = subprocess.run(["sudo", "-E", "apt-get", "install", "-y", pkg],
                             env=env, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        bot.reply_to(message, "❌ Install timed out.")
        return

    if res.returncode == 0:
        bot.reply_to(message, f"✅ <b>{html.escape(pkg)}</b> installed successfully!", parse_mode="HTML")
    else:
        err = html.escape((res.stderr or res.stdout)[-3000:])
        bot.reply_to(message, f"❌ Failed:\n{pre(err)}", parse_mode="HTML")


@bot.message_handler(commands=["sh"])
def run_shell(message):
    if not is_auth(message.chat.id):
        return
    if not SHELL_ENABLED:
        bot.reply_to(message, "🔒 /sh is disabled. Enable it in the panel's Telegram setup (ENABLE_SHELL).")
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        bot.reply_to(message, "Usage: <code>/sh command</code>", parse_mode="HTML")
        return
    bot.reply_to(message, pre(run_cmd(parts[1], timeout=120)), parse_mode="HTML")


# ---------------------------------------------------------------- callbacks
def show_category(cat, chat_id, msg_id):
    safe_edit(category_text(cat), chat_id, msg_id, category_kb(cat))


@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    if not is_auth(chat_id):
        bot.answer_callback_query(call.id, "Unauthorized!")
        return
    bot.answer_callback_query(call.id)
    data = call.data

    try:
        # ---- navigation
        if data == "menu_main":
            safe_edit(dashboard_text(), chat_id, msg_id, main_menu_kb())

        elif data in CATEGORIES or data in ("cat_cf", "cat_bak"):
            show_category(data, chat_id, msg_id)

        # ---- generic read-only actions
        elif data in SIMPLE_ACTIONS:
            title, cmd, back = SIMPLE_ACTIONS[data]
            safe_edit(f"⏳ <b>{html.escape(title)}</b>\nLoading...", chat_id, msg_id)
            safe_edit(result_text(title, run_cmd(cmd)), chat_id, msg_id, result_kb(data, back))

        # ---- confirmed restarts
        elif data.startswith("rst_ask:"):
            key = data.split(":", 1)[1]
            name, _cmd, back = RESTART_ACTIONS[key]
            safe_edit(f"⚠️ <b>Restart {html.escape(name)}?</b>\n{LINE}\nThe service will be briefly unavailable.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Restart", f"rst_do:{key}", back))

        elif data.startswith("rst_do:"):
            key = data.split(":", 1)[1]
            name, cmd, back = RESTART_ACTIONS[key]
            safe_edit(f"⏳ <b>Restarting {html.escape(name)}...</b>", chat_id, msg_id)
            out = run_cmd(cmd)
            safe_edit(result_text(f"🔄 {name} status", out), chat_id, msg_id, back_only_kb(back))

        # ---- backups
        elif data == "act_backup":
            trigger_backup(chat_id)

        elif data == "bk_list":
            files = list_backups()[:10]
            if files:
                body = "\n".join(f"{datetime.fromtimestamp(m):%Y-%m-%d %H:%M}  {s / 1024 / 1024:7.1f} MB  {n}"
                                 for m, s, n in files)
            else:
                body = "No backups yet."
            safe_edit(result_text("📋 Latest backups (10)", html.escape(body)), chat_id, msg_id,
                      result_kb("bk_list", "cat_bak"))

        elif data == "bk_clean_ask":
            safe_edit(f"🧹 <b>Delete backups older than {BACKUP_RETENTION_DAYS} days?</b>\n{LINE}\nThis cannot be undone.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Delete", "bk_clean_do", "cat_bak"))

        elif data == "bk_clean_do":
            removed, freed = clean_old_backups()
            safe_edit(f"🧹 Removed <b>{removed}</b> old backup(s), freed {freed:.1f} MB.", chat_id, msg_id,
                      back_only_kb("cat_bak"))

        elif data == "bk_auto":
            st = load_state()
            st["auto_backup"] = not st.get("auto_backup", False)
            if st["auto_backup"] and datetime.now().hour >= BACKUP_HOUR:
                st["last_auto"] = datetime.now().strftime("%Y-%m-%d")   # first run is tomorrow, not right now
            save_state(st)
            show_category("cat_bak", chat_id, msg_id)

        # ---- Cloudflare
        elif data == "cf_help":
            safe_edit(CF_HELP, chat_id, msg_id, back_only_kb("cat_cf"))

        elif data == "cf_inst_ask":
            safe_edit(f"📥 <b>Install cloudflared?</b>\n{LINE}\nDownloads the official package from Cloudflare's GitHub releases.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Install", "cf_inst_do", "cat_cf"))

        elif data == "cf_inst_do":
            safe_edit("⏳ <b>Installing cloudflared...</b>", chat_id, msg_id)
            out = run_cmd(CF_INSTALL_CMD, timeout=240)
            safe_edit(result_text("📥 cloudflared install", out), chat_id, msg_id, back_only_kb("cat_cf"))

        elif data.startswith("cf_ask:"):
            port = int(data.split(":", 1)[1])
            if port != PANEL_PORT:
                return
            safe_edit(f"⚠️ <b>Expose the Ignite Panel (:{port}) to the internet?</b>\n{LINE}\n"
                      "Anyone with the link can reach the login page. Keep it short-lived and stop it when done.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Expose", f"cf_quick:{port}", "cat_cf"))

        elif data.startswith("cf_quick:"):
            port = int(data.split(":", 1)[1])
            if port not in (APP_PORT, PANEL_PORT):
                return
            safe_edit(f"⏳ <b>Starting quick tunnel to :{port}...</b>\nThis takes up to 40 seconds.", chat_id, msg_id)
            url, _unit, err = cf_start_quick(port)
            if err:
                safe_edit(f"❌ <b>Quick tunnel failed</b>\n{pre(html.escape(err))}", chat_id, msg_id, back_only_kb("cat_cf"))
            else:
                safe_edit(f"✅ <b>Quick tunnel is live</b>\n{LINE}\n<code>{html.escape(url)}</code>\n\n"
                          f"Forwarding to <code>localhost:{port}</code>\n"
                          f"⏳ Stops automatically after {QUICK_MAX_SECONDS // 60} minutes.",
                          chat_id, msg_id, _kb([[("⏹ Stop Tunnel", "cf_quick_stop")],
                                                [("🔙 Back", "cat_cf"), HOME]]))

        elif data == "cf_quick_stop":
            n = cf_stop_quick()
            safe_edit(f"⏹ Stopped {n} quick tunnel(s)." if n else "No quick tunnel was running.",
                      chat_id, msg_id, back_only_kb("cat_cf"))

        elif data == "cf_qlogs":
            units = cf_quick_units()
            if units:
                body = capture(["sudo", "journalctl", "-u", units[0], "-n", "25", "--no-pager", "-o", "cat"], 15)
            else:
                body = "No quick tunnel is running."
            safe_edit(result_text("📄 Quick Tunnel Logs", html.escape(body[-3300:])), chat_id, msg_id,
                      result_kb("cf_qlogs", "cat_cf"))

        elif data == "cf_rm_ask":
            safe_edit(f"🗑 <b>Remove the named tunnel service?</b>\n{LINE}\n"
                      "Your domain will stop working until you connect it again with /cf_token.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Remove", "cf_rm_do", "cat_cf"))

        elif data == "cf_rm_do":
            out = capture(["sudo", "cloudflared", "service", "uninstall"], 60)
            safe_edit(result_text("🗑 Named tunnel removed", html.escape(out[-1500:] or "Done")),
                      chat_id, msg_id, back_only_kb("cat_cf"))

        # ---- power
        elif data == "ask_reboot":
            safe_edit(f"⚠️ <b>Confirm Server Reboot?</b>\n{LINE}\nThe server will restart and be back online in about 1 minute.",
                      chat_id, msg_id, confirm_kb("✅ Yes, Reboot Now", "do_reboot", "cat_pwr"))
        elif data == "do_reboot":
            safe_edit("🔄 <b>Server is rebooting now...</b>", chat_id, msg_id)
            subprocess.Popen("sleep 2; sudo reboot", shell=True)

        elif data == "ask_poweroff":
            safe_edit(f"🚨 <b>Confirm Full Power Off?</b>\n{LINE}\nYou will need physical/BIOS access to turn the machine back on!",
                      chat_id, msg_id, confirm_kb("🔌 Yes, Shut Down", "do_poweroff", "cat_pwr"))
        elif data == "do_poweroff":
            safe_edit("🔌 <b>Server is shutting down now...</b>", chat_id, msg_id)
            subprocess.Popen("sleep 2; sudo poweroff", shell=True)

        else:
            print(f"Unknown callback: {data}")

    except Exception as e:
        bot.send_message(chat_id, f"❌ Error: {html.escape(str(e))}", parse_mode="HTML")


if __name__ == "__main__":
    print("Bot started.")
    threading.Thread(target=scheduler_loop, daemon=True).start()
    bot.infinity_polling(timeout=20, long_polling_timeout=20)
