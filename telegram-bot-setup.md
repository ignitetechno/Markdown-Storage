# 🖥️ Ignite Server Control Bot + Health Monitor — Ubuntu Install Guide

Ei guide e duita file Ubuntu server e install korar **step-by-step** niyom deya ache:

| File | Ki kaj kore | Kivabe chole |
|---|---|---|
| `tg-control-bot.py` | Telegram theke server control (dashboard, restart, backup, Cloudflare tunnel, logs, reboot) | `systemd` service hishebe 24/7 |
| `health-monitor.sh` | Nginx / PostgreSQL / Spring Boot / Cloudflared dead hole auto-restart + Telegram alert. Disk, RAM, CPU load high hole alert | `cron` e prottek **5 minute** e (root hishebe) |

> ✅ Tested for: **Ubuntu 22.04 / 24.04** (amd64 ba arm64)

---

## 📋 Shuru korar age ja ja lagbe

- Ubuntu server e **SSH access** + `sudo` permission
- Telegram account
- Server e ei service gulo already thakle bhalo (na thakle bot/monitor oi part skip kore, kono problem nei):
  - `nginx`, `postgresql`, `spring-app.service`, `cloudflared` (optional)
- Bot er default assumption (nijer setup onujayi `/etc/tg-bot.env` e change kora jay):

| Jinis | Default |
|---|---|
| Database name | `lims_prod` |
| Backend service name | `spring-app.service` |
| Backend port | `8585` |
| Frontend (nginx) port | `4200` |
| Panel port | `9090` |
| Backup folder | `/var/backups/lims` |
| Backend `.env` path | `/var/www/backend/.env` |

---

## 🧭 Overview (kon step e ki hobe)

1. Telegram Bot banano + Chat ID neya
2. Server e package install
3. Bot user + folder + Python environment toiri
4. File gulo server e upload
5. Secret config file (`/etc/tg-bot.env`)
6. Bot ke systemd service banano
7. Health monitor cron set kora
8. Test kora
9. (Optional) Fail2Ban, UFW, timezone

---

## 1️⃣ Telegram Bot banano + Chat ID neya

### 1.1 Bot Token

1. Telegram e **@BotFather** open koro
2. `/newbot` pathao
3. Bot er name dao (jemon: `Ignite Server Bot`)
4. Username dao (**`bot`** diye shesh hote hobe, jemon: `ignite_server_bot`)
5. BotFather ekta **token** dibe, dekhte emon:
   ```
   123456789:AAExampleTokenTextHere
   ```
   📌 Eta kothao share korba na. Je pabe se tomar server control korte parbe.

### 1.2 Bot ke `/start` dao

Tomar notun bot er chat open kore **Start** chapo ba `/start` pathao.
> ⚠️ Eta na korle bot (ar health monitor) tomake **kono message pathate parbe na**.

### 1.3 Chat ID ber kora

**Option A (sohoj):** Telegram e **@userinfobot** ke `/start` dao, se tomar `Id` dibe.

**Option B:** bot ke kono message pathiye server e ei command chalao (`<TOKEN>` er jaygay tomar token):
```bash
curl -s "https://api.telegram.org/bot<TOKEN>/getUpdates"
```
Output e `"chat":{"id":123456789,...` — ei number-ta tomar **Chat ID**.

> Group e use korle Chat ID **minus (-)** diye shuru hoy. Seta-o thik ache.
> Bot **shudhu ei ekta Chat ID** er command e response dey. Onno keu pathale ignore kore.

---

## 2️⃣ Server e package install

SSH diye server e dhuko, tarpor:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip curl util-linux
```

> `flock` (health monitor e lage) `util-linux` er sathe ashe — normally already installed thake.

**Optional kintu recommended** (bot er Security menu er jonno):

```bash
sudo apt install -y fail2ban ufw
```

---

## 3️⃣ Bot user, folder, Python environment

### 3.1 Dedicated user banano

Bot ke `root` diye na chalaye alada user diye chalano bhalo:

```bash
sudo adduser --system --group --home /opt/tg-bot tgbot
```

### 3.2 sudo permission dao

Bot er onek feature (`systemctl restart`, `journalctl`, `pg_dump`, `reboot`, `cloudflared` etc.) `sudo` use kore, tai **password chhara sudo** lagbe:

```bash
echo 'tgbot ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/tgbot
sudo chmod 440 /etc/sudoers.d/tgbot
sudo visudo -cf /etc/sudoers.d/tgbot
```

Last command e `parsed OK` dekhale thik ache.

> ⚠️ **Security note:** Eta prai root access er moto. Tai Telegram account e **2-step verification (Settings → Privacy → Two-Step Verification)** on rakho, ar token secret rakho.

### 3.3 Folder gulo banano

```bash
# Bot er code folder
sudo mkdir -p /opt/tg-bot
sudo chown tgbot:tgbot /opt/tg-bot

# Backup folder (bot er user ke write korte hobe)
sudo mkdir -p /var/backups/lims
sudo chown tgbot:tgbot /var/backups/lims
sudo chmod 750 /var/backups/lims

# Health monitor er state folder
sudo mkdir -p /var/lib/ignite-panel/monitor
```

### 3.4 Python virtual environment + library

Ubuntu 24.04 e system pip e direct install block kore, tai `venv` use kora hocche:

```bash
sudo -u tgbot python3 -m venv /opt/tg-bot/venv
sudo -u tgbot /opt/tg-bot/venv/bin/pip install --upgrade pip
sudo -u tgbot /opt/tg-bot/venv/bin/pip install pyTelegramBotAPI
```

Check:
```bash
sudo -u tgbot /opt/tg-bot/venv/bin/python -c "import telebot; print('telebot OK')"
```

---

## 4️⃣ File gulo server e upload

### Tomar PC theke (Windows PowerShell / Linux / Mac terminal):

```bash
scp tg-control-bot.py health-monitor.sh robiulhossain@192.168.1.108:/tmp/
```

(Port alada hole: `scp -P PORT ...`)

### Server e giye jaygamoto rakho:

```bash
# Bot
sudo mv /tmp/tg-control-bot.py /opt/tg-bot/tg-control-bot.py
sudo chown tgbot:tgbot /opt/tg-bot/tg-control-bot.py
sudo chmod 640 /opt/tg-bot/tg-control-bot.py

# Health monitor
sudo mv /tmp/health-monitor.sh /usr/local/bin/health-monitor.sh
sudo chown root:root /usr/local/bin/health-monitor.sh
sudo chmod 755 /usr/local/bin/health-monitor.sh
```

> 💡 Windows e file edit korle line ending (CRLF) problem hote pare. Fix:
> ```bash
> sudo apt install -y dos2unix
> sudo dos2unix /usr/local/bin/health-monitor.sh /opt/tg-bot/tg-control-bot.py
> ```

---

## 5️⃣ Secret config file — `/etc/tg-bot.env`

**Duita script-i** ei ekta file theke secret pore, tai token kothao code e lekha nei.

```bash
sudo nano /etc/tg-bot.env
```

Ei content paste koro (**nijer value dao**):

```bash
# ===== Required =====
BOT_TOKEN="123456789:AAExampleTokenTextHere"
ALLOWED_CHAT_ID="123456789"
SERVER_LABEL="IGNITE LIMS"

# ===== Optional (default value diye deya, dorkar hole change koro) =====
DB_NAME="lims_prod"
API_PORT="8585"
APP_PORT="4200"
PANEL_PORT="9090"
BACKUP_RETENTION_DAYS="14"
BACKUP_HOUR="2"

# Health monitor er limit
BACKEND_PORT="8585"
COOLDOWN="3600"
DISK_LIMIT="85"
RAM_LIMIT="85"
LOAD_LIMIT="4.0"

# Telegram theke /sh ar /install command. 0 = bondho (recommended), 1 = chalu
ENABLE_SHELL="0"
```

Save: `Ctrl+O` → `Enter` → `Ctrl+X`

Permission lock kore dao (shudhu root porte parbe):

```bash
sudo chown root:root /etc/tg-bot.env
sudo chmod 600 /etc/tg-bot.env
```

### 📝 Config er bishoy

| Variable | Mane |
|---|---|
| `BOT_TOKEN` | BotFather er token (**required**) |
| `ALLOWED_CHAT_ID` | Shudhu ei Chat ID bot control korte parbe (**required**) |
| `SERVER_LABEL` | Dashboard o alert e server er nam |
| `DB_NAME` | Backup nite je PostgreSQL database |
| `BACKUP_HOUR` | Daily auto-backup er ghonta (**server time** onujayi, 0-23) |
| `BACKUP_RETENTION_DAYS` | Koy din er purono backup rakhbe |
| `COOLDOWN` | Ekoi alert abar pathate koto second wait korbe (3600 = 1 ghonta) |
| `DISK_LIMIT` / `RAM_LIMIT` | % er upor gele alert |
| `LOAD_LIMIT` | 1-minute load average er upor gele alert |
| `ENABLE_SHELL` | `1` korle Telegram theke `/sh` o `/install` kaj korbe. **Risky**, dorkar na hole `0` rakho |

> ⚠️ Value gulo double quote `" "` er moddhe rakho, space thakle o problem hobe na.

---

## 6️⃣ Bot ke systemd service banano (24/7 chalu thakbe)

```bash
sudo nano /etc/systemd/system/tg-control-bot.service
```

Paste koro:

```ini
[Unit]
Description=Telegram Server Control Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=tgbot
Group=tgbot
WorkingDirectory=/opt/tg-bot
EnvironmentFile=/etc/tg-bot.env
ExecStart=/opt/tg-bot/venv/bin/python /opt/tg-bot/tg-control-bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

> ⚠️ Ekhane `NoNewPrivileges=true` ba `ProtectSystem=` dhoroner hardening option **add koro na** — bot er `sudo` kaj korbe na.

Chalu koro:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tg-control-bot.service
```

Status dekho:

```bash
sudo systemctl status tg-control-bot.service --no-pager
sudo journalctl -u tg-control-bot.service -n 30 --no-pager
```

Log e `Bot started.` dekhle bot chalu hoyeche ✅

**Telegram e giye** bot ke `/menu` pathao — Control Dashboard asbe.

---

## 7️⃣ Health Monitor — cron set kora

Prottek 5 minute e **root** hishebe chalbe (`/etc/cron.d` e user field lage):

```bash
sudo nano /etc/cron.d/ignite-health-monitor
```

Paste koro (**shesh e ekta blank line must**):

```cron
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
*/5 * * * * root /usr/local/bin/health-monitor.sh >> /var/log/ignite-health-monitor.log 2>&1

```

Permission:

```bash
sudo chown root:root /etc/cron.d/ignite-health-monitor
sudo chmod 644 /etc/cron.d/ignite-health-monitor
sudo systemctl restart cron
```

Log file er size control (optional, recommended):

```bash
sudo tee /etc/logrotate.d/ignite-health-monitor >/dev/null <<'EOF'
/var/log/ignite-health-monitor.log {
    weekly
    rotate 4
    compress
    missingok
    notifempty
}
EOF
```

### Monitor ki ki check kore

- ✅ **Nginx, PostgreSQL, Spring Boot, Cloudflare tunnel** — dead hole auto-restart, result Telegram e
- ✅ Spring Boot chole kintu port `8585` e answer dey na → **2 ta consecutive check (~5-10 min)** por restart
- 💾 Disk, 🐢 RAM, 🔥 CPU load limit cross korle alert
- 🔁 Same alert **COOLDOWN** er moddhe abar ashe na
- ✅ Problem thik hoye gele "OK" message ashe

> Je service server e install nei (jemon `cloudflared` na thakle) monitor oita **silently skip** kore.

---

## 8️⃣ Test kora

### 8.1 Bot test

Telegram e bot ke pathao:

| Command | Expected |
|---|---|
| `/menu` | Dashboard + button menu |
| `/status` | Server health report |
| `/backup` | PostgreSQL backup ber kore file pathabe (49 MB er beshi hole server e save thake) |

Menu theke **Monitoring → Ports** e click kore dekho sudo kaj korche kina.

### 8.2 Health monitor manually chalao

```bash
sudo /usr/local/bin/health-monitor.sh; echo "exit code: $?"
```

`exit code: 0` mane thik ache. Kono error thakle screen e dekhabe.

### 8.3 Alert test (fake alert)

Disk limit 1% kore chalao — jeheitu disk 1% er beshi use hoy, alert **ashbei**:

```bash
sudo DISK_LIMIT=1 /usr/local/bin/health-monitor.sh
```

Telegram e `💾 DISK WARNING` message ashbe. Tarpor normal vabe abar chalao:

```bash
sudo /usr/local/bin/health-monitor.sh
```

Ekhon `✅ OK ... disk usage is back to normal` message ashbe — mane alert + resolve duita-i kaj korche.

> 💡 Test e alert na ashle: step 1.2 (`/start`) kora hoyeche kina check koro.

### 8.4 Cron cholche kina

5-10 minute por:

```bash
sudo tail -n 20 /var/log/ignite-health-monitor.log
sudo grep CRON /var/log/syslog | tail -n 5
```

Log empty thaka **normal** (script shudhu error hole kichu likhe).

---

## 9️⃣ Optional extra setup

### Server timezone (auto-backup time thik rakhte)

`BACKUP_HOUR` **server er time** onujayi chole.

```bash
timedatectl                                   # ekhon kon timezone
timedatectl list-timezones | grep -i <city>   # nijer timezone khuje ber koro
sudo timedatectl set-timezone Region/City     # set koro
```

### Daily auto-backup chalu kora

Telegram → `/menu` → **💾 Backups** → **⏰ Auto Daily: OFF** e click → **ON ✅** hoye jabe.
Prottek din `BACKUP_HOUR` er por backup bot Telegram e pathabe, ar purono backup clean korbe.

### Cloudflare Tunnel (optional)

`/menu` → **☁️ Cloudflare**:
- **Install cloudflared** — bot nijei official package install kore dibe
- **Quick tunnel** — account chhara temporary `trycloudflare.com` link (auto-stop 60 min)
- **Named tunnel** — nijer domain: Cloudflare Zero Trust → Tunnels e tunnel baniye token niye bot e pathao:
  ```
  /cf_token YOUR_TOKEN
  ```
  (Bot message-ta sathe sathe delete kore dey.)

### UFW firewall (soborkom shabdhane!)

> ⚠️ **Age SSH allow koro, nahole server er baire lock hoye jabe!**

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

---

## 🛠️ Troubleshooting

| Problem | Karon / Solution |
|---|---|
| Bot start e `KeyError: 'BOT_TOKEN'` | `/etc/tg-bot.env` nei ba `EnvironmentFile` path vul. `sudo systemctl cat tg-control-bot` diye check koro |
| Bot chole kintu Telegram e reply dey na | `ALLOWED_CHAT_ID` vul — onno ID hole bot **chup kore ignore** kore. Chat ID abar check koro |
| `409 Conflict: terminated by other getUpdates request` | Ekoi token diye **2 ta bot instance** cholche. Onno jaygay (PC/onno server) bot bondho koro. Local check: `ps aux \| grep tg-control-bot` |
| Button click e `sudo: a password is required` | `/etc/sudoers.d/tgbot` nei. Step 3.2 abar koro |
| `/backup` fail: `Permission denied` | `sudo chown tgbot:tgbot /var/backups/lims` |
| `/backup` fail: `database "..." does not exist` | `/etc/tg-bot.env` e `DB_NAME` thik koro, tarpor `sudo systemctl restart tg-control-bot` |
| Backend Logs e kichu ashe na | Bot age `/var/log/lims/backend*.log` khoje, na pele `journalctl -u spring-app.service` dekhay. Service nam alada hole script e `SERVICE_APP` change korte hobe |
| View .env: `.env not found` | Bot `/var/www/backend/.env` khoje. Tomar path alada hole script e change koro |
| Monitor: `Cannot read /etc/tg-bot.env` | File nei ba permission. `ls -l /etc/tg-bot.env` (root:root 600 hobe) |
| Monitor: `BOT_TOKEN / ALLOWED_CHAT_ID missing` | Env file e value empty ba nam vul |
| Monitor alert pathay na | 1) `/start` dewa hoyeche? 2) `sudo /usr/local/bin/health-monitor.sh` manually chalaye error dekho 3) `/etc/cron.d/ignite-health-monitor` er shesh e blank line ache? |
| Script e `bad interpreter` / `\r` error | Windows line ending. `sudo dos2unix <file>` |
| Alert bar bar ashche | `COOLDOWN` barao (jemon `7200`) ba limit gulo baran |
| Quick tunnel URL ashe na | `cloudflared` install kora ache kina dekho; bot e **Quick Logs** button e click koro |

Useful command gulo:

```bash
# Bot er live log
sudo journalctl -u tg-control-bot.service -f

# Bot restart
sudo systemctl restart tg-control-bot.service

# Monitor er last state files (kon alert active)
ls -l /var/lib/ignite-panel/monitor/
```

---

## 🔄 Update korar niyom (notun version er file hole)

```bash
# Bot
sudo cp /tmp/tg-control-bot.py /opt/tg-bot/tg-control-bot.py
sudo chown tgbot:tgbot /opt/tg-bot/tg-control-bot.py
sudo systemctl restart tg-control-bot.service

# Health monitor (cron nijei notun file use korbe, restart lagbe na)
sudo cp /tmp/health-monitor.sh /usr/local/bin/health-monitor.sh
sudo chmod 755 /usr/local/bin/health-monitor.sh
```

Config (`/etc/tg-bot.env`) change korle:
```bash
sudo systemctl restart tg-control-bot.service   # monitor next run e nijei notun value pabe
```

---

## 🗑️ Uninstall (shob muche felte chaile)

```bash
sudo systemctl disable --now tg-control-bot.service
sudo rm /etc/systemd/system/tg-control-bot.service
sudo systemctl daemon-reload

sudo rm /etc/cron.d/ignite-health-monitor /etc/logrotate.d/ignite-health-monitor
sudo rm /usr/local/bin/health-monitor.sh
sudo rm -r /var/lib/ignite-panel/monitor

sudo rm /etc/sudoers.d/tgbot
sudo rm /etc/tg-bot.env
sudo rm -r /opt/tg-bot
sudo deluser tgbot
# Backup file gulo /var/backups/lims e thakbe — dorkar na hole alada kore muche felo
```

Tarpor BotFather e giye `/revoke` diye token bondho kore dao.

---

## 🔐 Security checklist

- [ ] Telegram e **Two-Step Verification** on
- [ ] `/etc/tg-bot.env` permission `600`, owner `root`
- [ ] `ENABLE_SHELL="0"` (dorkar na hole)
- [ ] Token kothao (chat, GitHub, screenshot) e share kora hoyni
- [ ] Token leak hole sathe sathe BotFather → `/revoke`
- [ ] Panel (`:9090`) quick tunnel e **shudhu dorkar hole** expose koro, kaj shesh hole stop koro
- [ ] Reboot / Power Off button e click korar age double check — Power Off korle physical access chhara chalu kora jabe na

---

## ⚡ Quick Summary (shob command ek jaygay)

```bash
# 1. Packages
sudo apt update && sudo apt install -y python3 python3-venv python3-pip curl util-linux fail2ban ufw

# 2. User + sudo
sudo adduser --system --group --home /opt/tg-bot tgbot
echo 'tgbot ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/tgbot
sudo chmod 440 /etc/sudoers.d/tgbot && sudo visudo -cf /etc/sudoers.d/tgbot

# 3. Folders
sudo mkdir -p /opt/tg-bot /var/backups/lims /var/lib/ignite-panel/monitor
sudo chown tgbot:tgbot /opt/tg-bot /var/backups/lims

# 4. Python env
sudo -u tgbot python3 -m venv /opt/tg-bot/venv
sudo -u tgbot /opt/tg-bot/venv/bin/pip install pyTelegramBotAPI

# 5. Files (/tmp e upload kora thakle)
sudo mv /tmp/tg-control-bot.py /opt/tg-bot/ && sudo chown tgbot:tgbot /opt/tg-bot/tg-control-bot.py
sudo mv /tmp/health-monitor.sh /usr/local/bin/ && sudo chmod 755 /usr/local/bin/health-monitor.sh

# 6. /etc/tg-bot.env banao (Step 5), /etc/systemd/system/tg-control-bot.service (Step 6),
#    /etc/cron.d/ignite-health-monitor (Step 7) — tarpor:
sudo chmod 600 /etc/tg-bot.env
sudo systemctl daemon-reload && sudo systemctl enable --now tg-control-bot.service
sudo systemctl restart cron
```

---

✅ **Done!** Telegram e `/menu` pathaye dekho — tomar server ekhon pocket e 🚀
