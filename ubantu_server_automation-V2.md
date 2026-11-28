# Ubuntu Server Full-Stack Auto-Deploy, Remote SSH & Automated DB Backup Guide (Complete v3)

এই গাইডটিতে একটি **Ubuntu Server (CasaOS সহ)**-এ শূন্য থেকে শুরু করে **PostgreSQL**, **Spring Boot**, **Angular (Nginx)**, **Ngrok**, **GitHub Actions Auto-Deploy**, **Real IP Remote SSH (Port 2222)**, এবং **PostgreSQL Daily Auto-Backup to GitHub Private Repo** সেটআপ করার সম্পূর্ণ ধাপগুলো কপি-পেস্টযোগ্য কমান্ডসহ দেওয়া হলো।

---

## ১. সার্ভার আর্কিটেকচার ও পোর্ট ম্যাপ

CasaOS-এর পোর্ট `80` সম্পূর্ণ অক্ষুণ্ণ রেখে প্রতিটি সার্ভিস আলাদা পোর্টে চালানো হয়েছে:

| সার্ভিস | পোর্ট / প্রোটোকল | ভূমিকা |
| :--- | :--- | :--- |
| **CasaOS Web UI** | `80` (HTTP) | সার্ভার ড্যাশবোর্ড (অক্ষুণ্ণ রাখা হয়েছে) |
| **Angular Frontend (Nginx)** | `4200` (HTTP) | ফ্রন্টএন্ড সার্ভ করা এবং `/api/` রিকোয়েস্ট ব্যাকএন্ডে ফরওয়ার্ড করা |
| **Spring Boot Backend** | `8080` (HTTP) | REST API ও বিজনেস লজিক (`lims_prod` ডাটাবেস যুক্ত) |
| **PostgreSQL Database** | `5432` (TCP) | প্রোডাকশন ডাটাবেস (`lims_prod`) |
| **Remote SSH Access** | `2222` (TCP) | কাস্টম পোর্টে নিরাপদ রিমোট SSH কানেকশন |
| **Ngrok Tunnel** | HTTPS → `4200` | স্ট্যাটিক ডোমেইনের মাধ্যমে পাবলিক ইন্টারনেটে ওয়েব অ্যাপ লাইভ রাখা |

---

## ২. সার্ভার প্রস্তুতি ও প্রয়োজনীয় প্যাকেজ ইনস্টলেশন

সার্ভার আপডেট করে **Java 21**, **Maven**, **Node.js 20**, **PostgreSQL**, **Nginx** এবং **Git** ইনস্টল করুন:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y openjdk-21-jdk maven postgresql postgresql-contrib nginx git curl unzip fail2ban
```

### Node.js 20 ইনস্টল (Angular বিল্ডের জন্য)
```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

### ফোল্ডার স্ট্রাকচার তৈরি
```bash
sudo mkdir -p /var/www/backend /var/www/frontend /home/ignite/db_backups
sudo chown -R ignite:ignite /var/www/backend /var/www/frontend /home/ignite/db_backups
```

---

## ৩. ফায়ারওয়াল (UFW) ও সার্ভার টাইমজোন সেটআপ

### ঢাকার টাইমজোন সেট করা (Cron Job সঠিক সময়ে চলার জন্য)
```bash
sudo timedatectl set-timezone Asia/Dhaka
timedatectl
```

### UFW ফায়ারওয়াল কনফিগারেশন
```bash
sudo ufw allow 80/tcp
sudo ufw allow 4200/tcp
sudo ufw allow 2222/tcp
sudo ufw --force enable
sudo ufw status
```

---

## ৪. PostgreSQL প্রোডাকশন ডাটাবেস সেটআপ

PostgreSQL-এ প্রবেশ করে `lims_prod` ডাটাবেস এবং ইউজার তৈরি করুন:

```bash
sudo -u postgres psql
```
SQL প্রম্পটে নিচের কমান্ডগুলো চালান:
```sql
CREATE DATABASE lims_prod;
CREATE USER lims_user WITH ENCRYPTED PASSWORD 'StrongPasswordHere';
GRANT ALL PRIVILEGES ON DATABASE lims_prod TO lims_user;
\c lims_prod
GRANT ALL ON SCHEMA public TO lims_user;
\q
```

---

## ৫. Spring Boot ব্যাকএন্ড ও অটো-স্টার্ট সার্ভিস

### ১. প্রোডাকশন `.env` ফাইল তৈরি (`/var/www/backend/.env`)
```bash
cat <<EOF > /var/www/backend/.env
DB_URL=jdbc:postgresql://localhost:5432/lims_prod
DB_USERNAME=lims_user
DB_PASSWORD=StrongPasswordHere
SERVER_PORT=8080
CORS_ALLOWED_ORIGINS=http://localhost:4200,http://192.168.0.129:4200,https://your-domain.ngrok-free.app
EOF
```

### ২. `spring-app.service` তৈরি
```bash
cat <<EOF | sudo tee /etc/systemd/system/spring-app.service
[Unit]
Description=Spring Boot Production Service
After=network.target postgresql.service

[Service]
User=ignite
WorkingDirectory=/var/www/backend
EnvironmentFile=/var/www/backend/.env
ExecStart=/usr/bin/java -jar /var/www/backend/app.jar
SuccessExitStatus=143
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable spring-app
```

---

## ৬. Angular ফ্রন্টএন্ড ও আলাদা Nginx সার্ভিস (Port 4200)

CasaOS-এর পোর্ট `80` যাতে কনফ্লিক্ট না করে, সেজন্য পোর্ট `4200`-এ আলাদা Nginx কনফিগারেশন ও সার্ভিস তৈরি করা হয়েছে:

### ১. `/etc/nginx/angular-4200.conf` তৈরি
```bash
cat <<'EOF' | sudo tee /etc/nginx/angular-4200.conf
worker_processes auto;
pid /run/nginx-angular.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml;

    server {
        listen 4200;
        server_name _;

        root /var/www/frontend;
        index index.html;

        location / {
            try_files $uri $uri/ /index.html;
        }

        location /api/ {
            proxy_pass http://127.0.0.1:8080/api/;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }
    }
}
EOF
```

### ২. `angular-nginx.service` তৈরি ও চালু করা
```bash
cat <<EOF | sudo tee /etc/systemd/system/angular-nginx.service
[Unit]
Description=Custom Nginx Server for Angular on Port 4200
After=network.target

[Service]
Type=forking
PIDFile=/run/nginx-angular.pid
ExecStartPre=/usr/sbin/nginx -t -c /etc/nginx/angular-4200.conf
ExecStart=/usr/sbin/nginx -c /etc/nginx/angular-4200.conf
ExecReload=/usr/sbin/nginx -s reload -c /etc/nginx/angular-4200.conf
ExecStop=/bin/kill -s QUIT $MAINPID
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now angular-nginx
```

---

## ৭. GitHub Actions Self-Hosted Runner ও Auto-Deploy

### ১. `ignite` ইউজারকে পাসওয়ার্ড ছাড়া সার্ভিস রিস্টার্টের অনুমতি দেওয়া
```bash
echo "ignite ALL=(ALL) NOPASSWD: /bin/systemctl restart spring-app, /bin/systemctl restart angular-nginx" | sudo tee /etc/sudoers.d/ignite-deploy
sudo chmod 440 /etc/sudoers.d/ignite-deploy
```

### ২. `.github/workflows/deploy.yml` ওয়ার্কফ্লো উদাহরণ
```yaml
name: Auto Deploy Full-Stack to Ubuntu

on:
  push:
    branches: [ main ]

jobs:
  deploy:
    runs-on: self-hosted
    steps:
      - uses: actions/checkout@v4

      - name: Build Spring Boot
        working-directory: ./backend
        run: |
          mvn clean package -DskipTests
          cp target/*.jar /var/www/backend/app.jar
          sudo systemctl restart spring-app

      - name: Build Angular
        working-directory: ./frontend
        run: |
          npm ci
          npm run build -- --configuration production
          rm -rf /var/www/frontend/*
          cp -r dist/*/browser/* /var/www/frontend/
          sudo systemctl restart angular-nginx
```

---

## ৮. Real IP দিয়ে অন্য নেটওয়ার্ক থেকে Remote SSH (Port 2222)

Ubuntu 24.04+ ভার্সনে `systemd` (`ssh.socket`) পোর্ট নিয়ন্ত্রণ করে। তাই কাস্টম পোর্ট `2222` ও IPv4 (`0.0.0.0:2222`) চালু করতে নিচের ধাপগুলো অনুসরণ করুন:

### ১. `/etc/ssh/sshd_config` আপডেট করা
```bash
sudo sed -i 's/^#Port 22/Port 2222/' /etc/ssh/sshd_config
sudo sed -i 's/^Port 22$/Port 2222/' /etc/ssh/sshd_config
echo "AddressFamily any" | sudo tee -a /etc/ssh/sshd_config
echo "ListenAddress 0.0.0.0" | sudo tee -a /etc/ssh/sshd_config
```

### ২. `ssh.socket` ওভাররাইড তৈরি ও সার্ভিস রিস্টার্ট
```bash
sudo mkdir -p /etc/systemd/system/ssh.socket.d
cat <<EOF | sudo tee /etc/systemd/system/ssh.socket.d/override.conf
[Socket]
ListenStream=
ListenStream=0.0.0.0:2222
ListenStream=[::]:2222
EOF

sudo systemctl daemon-reload
sudo systemctl restart ssh.socket ssh
sudo ss -tulpn | grep 2222
```

### ৩. রাউটার কনফিগারেশন (Port Forwarding + DHCP Reservation)
1. **DHCP Reservation:** রাউটারের অ্যাডমিন প্যানেল থেকে সার্ভারের লোকাল IP (যেমন `192.168.0.129`) ফিক্সড করে দিন।
2. **Port Forwarding:**
   * **External / WAN Port:** `2222`
   * **Internal / LAN IP:** `192.168.0.129`
   * **Internal / LAN Port:** `2222`
   * **Protocol:** `TCP`

### ৪. অন্য নেটওয়ার্ক থেকে কানেক্ট করা
*(নোট: একই Wi-Fi-তে থাকলে অনেক রাউটার Hairpin NAT সীমাবদ্ধতার কারণে `Connection refused` দেয়; তাই মোবাইল ডাটা বা অন্য নেটওয়ার্ক থেকে টেস্ট করুন)*:
```bash
ssh -p 2222 ignite@118.179.36.232
```

### ৫. Fail2Ban ব্রুট-ফোর্স প্রোটেকশন চালু রাখা
```bash
sudo systemctl enable --now fail2ban
sudo fail2ban-client status sshd
```

---

## ৯. PostgreSQL ডেইলি অটো-ব্যাকআপ ও GitHub Private Repo সিঙ্ক

প্রতিদিন রাত ২:০০ টায় `lims_prod` ডাটাবেসের কম্প্রেসড ব্যাকআপ নিয়ে অটোমেটিক GitHub Private Repo-তে পুশ করা এবং ৭ দিনের পুরোনো ব্যাকআপ ডিলিট করার সেটআপ:

### ১. GitHub-এ Private Repository ও Fine-Grained Token তৈরি
1. GitHub-এ একটি Private Repo তৈরি করুন (যেমন: `ignitetechno/Ubantu-Server-Database-Auto-Backup`)।
2. **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token** থেকে ওই নির্দিষ্ট রিপোজিটরির জন্য **Contents: Read and write** পারমিশনসহ টোকেন (`github_pat_...`) তৈরি করুন।

### ২. `/home/ignite/db_backups` ফোল্ডারে Git ইনিশিয়ালাইজ করা
*(কমান্ডে `YOUR_TOKEN` এর জায়গায় আপনার আসল PAT টোকেন বসান)*:
```bash
cd /home/ignite/db_backups
git init
git branch -M main
git config user.name "Ignite Backup Bot"
git config user.email "backup@igniteserver.local"
git remote add origin "https://ignitetechno:YOUR_TOKEN@github.com/ignitetechno/Ubantu-Server-Database-Auto-Backup.git"

sudo chown -R ignite:ignite /home/ignite/db_backups
sudo git config --global --add safe.directory /home/ignite/db_backups
```

### ৩. ব্যাকআপ ও অটো-পুশ স্ক্রিপ্ট তৈরি (`/usr/local/bin/pg_backup.sh`)
```bash
cat <<'EOF' | sudo tee /usr/local/bin/pg_backup.sh
#!/bin/bash

DB_NAME="lims_prod"
BACKUP_DIR="/home/ignite/db_backups"
DATE=$(date +"%Y-%m-%d_%H-%M-%S")
FILENAME="$BACKUP_DIR/${DB_NAME}_$DATE.sql.gz"

# ১. ডাটাবেস ডাম্প ও কম্প্রেস করা
sudo -u postgres pg_dump "$DB_NAME" | gzip > "$FILENAME"

# ২. ৭ দিনের পুরোনো ব্যাকআপ ফাইল অটো-ডিলিট করা
find "$BACKUP_DIR" -type f -name "*.sql.gz" -mtime +7 -delete

# ৩. ফাইল পারমিশন ঠিক রাখা
chown -R ignite:ignite "$BACKUP_DIR"

# ৪. GitHub Private Repo-তে অটো-পুশ করা
cd "$BACKUP_DIR" || exit
git add -A
git commit -m "Auto DB backup: $DATE"
git push -u origin main

echo "[$DATE] Backup & GitHub push completed: $FILENAME" >> "$BACKUP_DIR/backup.log"
EOF

sudo chmod +x /usr/local/bin/pg_backup.sh
```

### ৪. ম্যানুয়ালি টেস্ট করা ও Cron Job সেট করা
প্রথমে স্ক্রিপ্টটি চালিয়ে পরীক্ষা করুন:
```bash
sudo /usr/local/bin/pg_backup.sh
```
এরপর প্রতিদিন রাত ২:০০ টায় অটোমেটিক চলার জন্য রুট `crontab`-এ যুক্ত করুন:
```bash
(sudo crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/pg_backup.sh") | sudo crontab -
sudo crontab -l
```

### ৫. প্রয়োজনে ব্যাকআপ থেকে ডাটাবেস রিস্টোর করার কমান্ড
```bash
gunzip -c /home/ignite/db_backups/lims_prod_YYYY-MM-DD_HH-MM-SS.sql.gz | sudo -u postgres psql -d lims_prod
```

---

## ১০. দ্রুত ট্রাবলশুটিং চিট-শিট

* **সব সার্ভিসের স্ট্যাটাস একসাথে দেখা:**
  ```bash
  sudo systemctl status postgresql spring-app angular-nginx ssh fail2ban --no-pager
  ```
* **লাইভ লগ দেখা:**
  ```bash
  sudo journalctl -u spring-app -f
  cat /home/ignite/db_backups/backup.log
  ```
* **SSH পোর্ট ও লোকাল IP চেক:**
  ```bash
  hostname -I
  sudo ss -tulpn | grep -E "2222|4200|8080"
  ```
* **Git Remote URL ভুল হলে সংশোধন:**
  ```bash
  cd /home/ignite/db_backups
  git remote set-url origin "https://ignitetechno:YOUR_TOKEN@github.com/ignitetechno/Ubantu-Server-Database-Auto-Backup.git"
  ```
