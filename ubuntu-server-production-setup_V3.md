# Ubuntu Server Production Setup & Automation Guide
**Stack:** Ubuntu Server • Spring Boot (Gradle Kotlin DSL) • Angular • PostgreSQL • Nginx • GitHub Self-Hosted Runner

এই গাইডটি অনুসরণ করে আপনি যেকোনো নতুন Ubuntu সার্ভারে আপনার ফুলস্ট্যাক অ্যাপ্লিকেশন (Spring Boot + Angular + PostgreSQL) প্রোডাকশন মানদণ্ডে ডিপ্লয়, সিকিউর এবং অটোমেট করতে পারবেন।

---

## ১. প্রয়োজনীয় প্যাকেজ ও এনভায়রনমেন্ট ইনস্টলেশন

সার্ভার আপডেট করে Java 21, Node.js, Nginx, PostgreSQL এবং সিকিউরিটি টুলস ইনস্টল করুন:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y openjdk-21-jdk nginx postgresql postgresql-contrib ufw fail2ban curl git logrotate unattended-upgrades
```

### Node.js (LTS) ইনস্টলেশন (Angular বিল্ড করার জন্য):
```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

---

## ২. ফোল্ডার কাঠামো ও পারমিশন সেটআপ

অ্যাপ্লিকেশন ফাইল রাখার জন্য `/var/www` ফোল্ডার প্রস্তুত করুন (ধরি সার্ভারের ইউজারনেম `ignite`):

```bash
sudo mkdir -p /var/www/backend/logs /var/www/frontend
sudo chown -R $USER:$USER /var/www/backend /var/www/frontend
```

---

## ৩. PostgreSQL ডাটাবেস সেটআপ ও সিকিউরিটি

ডাটাবেস তৈরি করুন এবং নিরাপত্তার জন্য শুধুমাত্র `localhost`-এ সীমাবদ্ধ রাখুন:

```bash
# ১. ডাটাবেস ও ইউজার পাসওয়ার্ড সেট করুন
sudo -u postgres psql -c "CREATE DATABASE lims_prod;"
sudo -u postgres psql -c "ALTER USER postgres WITH PASSWORD 'YOUR_STRONG_DB_PASSWORD';"

# ২. বাইরের ইন্টারনেট থেকে সরাসরি অ্যাক্সেস বন্ধ রাখা (শুধু localhost)
sudo sed -i "s/^#*listen_addresses.*/listen_addresses = 'localhost'/g" /etc/postgresql/*/main/postgresql.conf
sudo systemctl restart postgresql
```

---

## ৪. Spring Boot Backend (Systemd Service & `.env`)

### ক. এনভায়রনমেন্ট ভ্যারিয়েবল ফাইল (`/var/www/backend/.env`):
```bash
cat << 'EOF' > /var/www/backend/.env
SERVER_PORT=8585
DATABASE_URL=jdbc:postgresql://localhost:5432/lims_prod
DATABASE_USERNAME=postgres
DATABASE_PASSWORD=YOUR_STRONG_DB_PASSWORD
JWT_SECRET=YOUR_LONG_RANDOM_SECRET_KEY
CORS_ALLOWED_ORIGINS=http://YOUR_PUBLIC_IP:4200,http://YOUR_LOCAL_IP:4200,http://localhost:4200
EOF
chmod 600 /var/www/backend/.env
```

### খ. Systemd সার্ভিস (`/etc/systemd/system/spring-app.service`):
```bash
sudo tee /etc/systemd/system/spring-app.service > /dev/null << 'EOF'
[Unit]
Description=Spring Boot Production Application
After=syslog.target network.target postgresql.service

[Service]
User=ignite
WorkingDirectory=/var/www/backend
EnvironmentFile=/var/www/backend/.env
ExecStart=/usr/bin/java -Xms512m -Xmx2048m -jar /var/www/backend/app.jar
SuccessExitStatus=143
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable spring-app.service
```

---

## ৫. Nginx Reverse Proxy, Rate Limiting, Bot Protection ও Maintenance Page

### ক. Nginx-এ Rate Limit জোন যুক্ত করা (`/etc/nginx/nginx.conf`):
```bash
sudo sed -i '/http {/a \    # Rate Limiting Zones
    limit_req_zone $binary_remote_addr zone=login_limit:10m rate=10r/m;
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=20r/s;
    limit_req_status 429;' /etc/nginx/nginx.conf
```

### খ. কাস্টম মেইনটেন্যান্স পেজ তৈরি (`/var/www/maintenance.html`):
```bash
sudo tee /var/www/maintenance.html > /dev/null << 'EOF'
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>System Maintenance</title>
    <style>
        body { font-family: 'Segoe UI', sans-serif; background: #f4f7f9; color: #333; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: #fff; padding: 40px 50px; border-radius: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.08); text-align: center; max-width: 480px; }
        .icon { font-size: 50px; margin-bottom: 15px; }
        h1 { color: #1e293b; font-size: 24px; margin-bottom: 10px; }
        p { color: #64748b; font-size: 16px; line-height: 1.6; }
        .badge { display: inline-block; margin-top: 15px; padding: 8px 16px; background: #e0f2fe; color: #0284c7; font-weight: 600; border-radius: 20px; font-size: 14px; }
    </style>
</head>
<body>
    <div class="card">
        <div class="icon">🛠️</div>
        <h1>System Under Maintenance</h1>
        <p>আমাদের সিস্টেমের জরুরি আপগ্রেডেশন ও মেইনটেন্যান্সের কাজ চলছে। সাময়িক অসুবিধার জন্য আমরা আন্তরিকভাবে দুঃখিত।</p>
        <div class="badge">⏳ আনুমানিক সময়: ২০ মিনিট</div>
    </div>
</body>
</html>
EOF
```

### গ. সাইট কনফিগারেশন (`/etc/nginx/sites-available/myapp`):
```bash
sudo tee /etc/nginx/sites-available/myapp > /dev/null << 'EOF'
server {
    listen 4200;
    server_name _;

    server_tokens off;
    client_max_body_size 25M;

    # ক্ষতিকর বট ও স্ক্যানার ব্লক
    if ($http_user_agent ~* (nikto|sqlmap|dirbuster|nmap|masscan|zgrab|gobuster|wpscan|acunetix|netsparker)) {
        return 403;
    }

    # Gzip Compression
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml;

    # Security Headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    # মেইনটেন্যান্স পেজ হ্যান্ডলার
    error_page 502 503 504 /maintenance.html;
    location = /maintenance.html {
        root /var/www;
        internal;
    }

    # Angular Frontend
    location / {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        root /var/www/frontend;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    # Cache Static Assets
    location ~* \.(?:js|css|png|jpg|jpeg|gif|ico|svg|woff2?)$ {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        root /var/www/frontend;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }

    # Login API (Strict Rate Limit)
    location = /api/v1/auth/login {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        limit_req zone=login_limit burst=5 nodelay;

        proxy_pass http://localhost:8585/api/v1/auth/login;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Backend API Reverse Proxy
    location /api/ {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        limit_req zone=api_limit burst=40 nodelay;

        proxy_pass http://localhost:8585/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 120s;
        proxy_send_timeout 120s;
        proxy_read_timeout 120s;
    }
}
EOF

sudo rm -f /etc/nginx/sites-enabled/default
sudo ln -sf /etc/nginx/sites-available/myapp /etc/nginx/sites-enabled/myapp
sudo nginx -t && sudo systemctl reload nginx
```

#### মেইনটেন্যান্স মোড কন্ট্রোল:
* **চালু করতে:** `sudo touch /var/www/maintenance.on`
* **বন্ধ করতে:** `sudo rm -f /var/www/maintenance.on`

---

## ৬. সার্ভার সিকিউরিটি হার্ডেনিং (SSH, Firewall, Fail2Ban & `/tmp`)

### ক. কাস্টম SSH পোর্ট (`2222`) ও Root লগইন বন্ধ করা:
```bash
sudo sed -i 's/^#*Port .*/Port 2222/g' /etc/ssh/sshd_config
sudo sed -i 's/^#*PermitRootLogin.*/PermitRootLogin no/g' /etc/ssh/sshd_config
sudo systemctl restart ssh
```

### খ. UFW ফায়ারওয়াল কনফিগারেশন:
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 2222/tcp
sudo ufw allow 4200/tcp
sudo ufw deny 5432/tcp
sudo ufw --force enable
```

### গ. Fail2Ban (Brute-Force প্রোটেকশন):
```bash
sudo tee /etc/fail2ban/jail.local > /dev/null << 'EOF'
[DEFAULT]
bantime = 3600
findtime = 600
maxretry = 3

[sshd]
enabled = true
port = 2222
logpath = %(sshd_log)s
backend = %(sshd_backend)s
EOF

sudo systemctl enable --now fail2ban
sudo systemctl restart fail2ban
```

### ঘ. `/tmp` ফোল্ডারে ম্যালওয়্যার এক্সিকিউশন বন্ধ করা (`noexec`):
```bash
sudo mount -o remount,noexec,nosuid /tmp
echo "tmpfs /tmp tmpfs defaults,noexec,nosuid 0 0" | sudo tee -a /etc/fstab
```

---

## ৭. GitHub Self-Hosted Runner ও CI/CD (`deploy.yml`)

### ক. সার্ভারে Runner ইনস্টল (Organization বা Repository পর্যায়ে):
```bash
mkdir -p ~/actions-runner && cd ~/actions-runner
# GitHub Settings -> Actions -> Runners -> New runner থেকে Download ও config.sh কমান্ড রান করুন
sudo ./svc.sh install $USER
sudo ./svc.sh start
```
*(নোট: `sudo systemctl restart` ও `sudo systemctl reload nginx` পাসওয়ার্ড ছাড়া চালানোর জন্য `sudo visudo`-এ `ignite ALL=(ALL) NOPASSWD: /bin/systemctl restart spring-app.service, /bin/systemctl reload nginx` যুক্ত করুন।)*

### খ. প্রোজেক্টের `.github/workflows/deploy.yml`:
```yaml
name: Auto Deploy Fullstack

on:
  push:
    branches: [ "testing" ]
  workflow_dispatch:

jobs:
  deploy:
    runs-on: self-hosted
    steps:
      - name: Checkout Code
        uses: actions/checkout@v4

      - name: Build & Deploy Spring Boot (Gradle)
        working-directory: ./backend
        run: |
          chmod +x gradlew
          ./gradlew clean bootJar -x test
          cp build/libs/*-SNAPSHOT.jar /var/www/backend/app.jar 2>/dev/null || cp $(ls build/libs/*.jar | grep -v '\-plain\.jar$' | head -n 1) /var/www/backend/app.jar
          sudo systemctl restart spring-app.service

      - name: Build & Deploy Angular
        working-directory: ./frontend
        run: |
          npm ci
          npm run build -- --configuration production
          rm -rf /var/www/frontend/*
          cp -r dist/*/browser/* /var/www/frontend/ 2>/dev/null || cp -r dist/*/* /var/www/frontend/
          sudo systemctl reload nginx
```

---

## ৮. অটোমেটিক লগ রোটেশন ও ডাটাবেস ব্যাকআপ

### ক. Logrotate (`/etc/logrotate.d/myapp-logs`):
```bash
sudo tee /etc/logrotate.d/myapp-logs > /dev/null << 'EOF'
/var/log/nginx/*.log /var/www/backend/logs/*.log {
    daily
    missingok
    rotate 7
    compress
    delaycompress
    notifempty
    create 0640 ignite ignite
    sharedscripts
    postrotate
        [ -f /var/run/nginx.pid ] && kill -USR1 `cat /var/run/nginx.pid`
    endscript
}
EOF
```

### খ. প্রতিদিন রাত ২টায় PostgreSQL অটো-ব্যাকআপ (`/usr/local/bin/pg_backup.sh`):
```bash
sudo tee /usr/local/bin/pg_backup.sh > /dev/null << 'EOF'
#!/bin/bash
BACKUP_DIR="/var/backups/postgresql"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
DB_NAME="lims_prod"

mkdir -p "$BACKUP_DIR"
su - postgres -c "pg_dump $DB_NAME" | gzip > "$BACKUP_DIR/${DB_NAME}_${TIMESTAMP}.sql.gz"
find "$BACKUP_DIR" -type f -name "*.sql.gz" -mtime +7 -delete
EOF

sudo chmod +x /usr/local/bin/pg_backup.sh
(sudo crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/pg_backup.sh") | sudo crontab -
```

---

## ৯. রিমোট ডাটাবেস অ্যাক্সেস (SSH Tunnel)
বাইরের নেটওয়ার্ক থেকে সরাসরি পোর্ট `5432` ওপেন না করে SSH টানেলের মাধ্যমে ডাটাবেসে যুক্ত হোন:
```bash
ssh -p 2222 -L 5433:localhost:5432 ignite@YOUR_PUBLIC_IP -N
```
এরপর লোকাল পিসি থেকে `localhost:5433` ব্যবহার করে pgAdmin বা Spring Boot-এ কানেক্ট করুন।
