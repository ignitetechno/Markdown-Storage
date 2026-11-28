# Ubuntu Server Full-Stack Auto-Deploy Complete Guide (v4)
**Spring Boot (Port 8585) + Angular Nginx (Port 4200) + PostgreSQL + Real IP (`118.179.36.232`) + GitHub Actions CI/CD**

---

## 1. Server Architecture & Port Map
To avoid conflicting with CasaOS (Port 80), Angular is served via the standard `nginx.service` on Port 4200, proxying `/api/` requests directly to Spring Boot on Port 8585.

| Service / Component | Port | Access / Binding | Systemd Service / Note |
| :--- | :--- | :--- | :--- |
| **CasaOS Dashboard** | `80` | LAN (`0.0.0.0:80`) | Left untouched for CasaOS Web UI |
| **Angular Frontend (Nginx)** | `4200` | Public & LAN (`0.0.0.0:4200`) | `nginx.service` (`/etc/nginx/sites-available/myapp`) |
| **Spring Boot Backend** | `8585` | Local / LAN (`0.0.0.0:8585`) | `spring-app.service` (API Server) |
| **PostgreSQL Database** | `5432` | Public & LAN (`0.0.0.0:5432`) | `postgresql.service` (DB: `lims_prod`) |
| **HL7 Lab Machine / Swing** | `2575` | LAN (`192.168.0.129:2575`) | TCP Listener for Lab Analyzer / Java Swing |

---

## 2. Server Dependencies & Firewall Setup
Update Ubuntu packages and install Java 21 (Full JDK for Swing/GUI & Spring Boot), Maven, Node.js 20, Nginx, PostgreSQL, and X11 tools:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y openjdk-21-jdk maven nginx postgresql postgresql-contrib curl git ufw xauth x11-apps

# Install Node.js 20 LTS (for Angular build on GitHub Runner)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs

# Verify versions
java -version && mvn -version && node -v && npm -v
```

Configure UFW Firewall (if enabled) so Port `4200`, `8585`, `5432`, `2575`, `80`, and `22` are allowed:
```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 4200/tcp
sudo ufw allow 8585/tcp
sudo ufw allow 5432/tcp
sudo ufw allow 2575/tcp
```

---

## 3. PostgreSQL Production Database & Remote Access Setup
Create the production database (`lims_prod`) and set the password:
```bash
sudo systemctl enable --now postgresql
sudo -u postgres psql << 'EOF'
ALTER USER postgres WITH PASSWORD 'root';
CREATE DATABASE lims_prod;
\q
EOF
```

Enable remote access on PostgreSQL (adjust version number `18` or `16` if needed):
```bash
sudo sed -i "s/^#listen_addresses = 'localhost'/listen_addresses = '*'/" /etc/postgresql/18/main/postgresql.conf
echo "host    all             all             0.0.0.0/0               scram-sha-256" | sudo tee -a /etc/postgresql/18/main/pg_hba.conf
sudo systemctl restart postgresql
```

---

## 4. Directory Structure, Signatures & Spring Boot Service
Create directories for backend, frontend, report signatures, Swing app, and logs:
```bash
sudo mkdir -p /var/www/backend/uploads/signatures /var/www/frontend /opt/swing-app /var/log/lims
sudo chown -R $USER:$USER /var/www /opt/swing-app /var/log/lims
chmod -R 755 /var/www/backend/uploads
```

Create the production environment file at `/var/www/backend/.env` with Real IP, Local IP, Port `8585`, and Signature directory:
```bash
cat << 'EOF' > /var/www/backend/.env
SPRING_PROFILES_ACTIVE=prod
SERVER_PORT=8585
DATABASE_URL=jdbc:postgresql://localhost:5432/lims_prod
DATABASE_USERNAME=postgres
DATABASE_PASSWORD=root
JWT_SECRET=c29tZS12ZXJ5LWxvbmctc2VjdXJlLXNlY3JldC1rZXktd2l0aC1hdC1sZWFzdC0zMi1ieXRlcy1sb25n
JWT_ISSUER=hospital-diagnostics
REPORT_SIGNATURE_DIR=/var/www/backend/uploads/signatures
CORS_ALLOWED_ORIGINS=http://118.179.36.232:4200,http://118.179.36.232,http://192.168.0.129:4200,http://localhost:4200
EOF
chmod 600 /var/www/backend/.env
```

Create the Spring Boot systemd service (`/etc/systemd/system/spring-app.service`):
```bash
sudo tee /etc/systemd/system/spring-app.service > /dev/null << 'EOF'
[Unit]
Description=Spring Boot LIMS Backend Service
After=network.target postgresql.service

[Service]
User=ignite
WorkingDirectory=/var/www/backend
EnvironmentFile=/var/www/backend/.env
ExecStart=/usr/bin/java -Xms512m -Xmx1536m -jar /var/www/backend/app.jar
SuccessExitStatus=143
Restart=always
RestartSec=5
StandardOutput=append:/var/log/lims/backend.log
StandardError=append:/var/log/lims/backend-error.log

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable spring-app.service
```

---

## 5. Standard Nginx Setup on Port 4200 (CasaOS Compatible)
Remove default port 80 sites so standard `nginx.service` runs cleanly on Port 4200 without conflicting with CasaOS:
```bash
sudo rm -f /etc/nginx/sites-enabled/* /etc/nginx/conf.d/default.conf

sudo tee /etc/nginx/sites-available/myapp > /dev/null << 'EOF'
server {
    listen 4200;
    server_name 118.179.36.232 192.168.0.129 _;

    server_tokens off;
    client_max_body_size 25M;

    # Gzip Compression
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css text/xml text/javascript application/javascript application/json application/xml;

    # Security Headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;

    # Angular Frontend
    location / {
        root /var/www/frontend;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    # Cache Static Angular Assets
    location ~* \.(?:js|css|png|jpg|jpeg|gif|ico|svg|woff2?)$ {
        root /var/www/frontend;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }

    # Spring Boot Backend Reverse Proxy (Port 8585)
    location /api/ {
        proxy_pass http://127.0.0.1:8585/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_connect_timeout 120s;
        proxy_send_timeout 120s;
        proxy_read_timeout 120s;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/myapp /etc/nginx/sites-enabled/myapp
sudo nginx -t && sudo systemctl enable --now nginx
sudo systemctl reload nginx
```

---

## 6. Java Swing & X11 Forwarding Setup (MobaXterm)
Enable X11 Forwarding in SSH so Swing desktop apps can be viewed on Windows:
```bash
sudo sed -i 's/^#X11Forwarding.*/X11Forwarding yes/' /etc/ssh/sshd_config
sudo systemctl restart ssh
```
To run the Swing JAR via MobaXterm (with X11 Forwarding checked):
```bash
cd /opt/swing-app
java -jar your-swing-app.jar
```

---

## 7. GitHub Actions Self-Hosted Runner & CI/CD
1. **Allow passwordless sudo for restarting `spring-app` and reloading standard `nginx`**:
```bash
echo "$USER ALL=(ALL) NOPASSWD: /bin/systemctl restart spring-app.service, /bin/systemctl reload nginx, /bin/systemctl restart nginx" | sudo tee /etc/sudoers.d/github-deploy
sudo chmod 440 /etc/sudoers.d/github-deploy
```

2. **Install the GitHub Self-Hosted Runner in `~/actions-runner`**:
```bash
mkdir -p ~/actions-runner && cd ~/actions-runner
curl -o actions-runner-linux-x64-2.321.0.tar.gz -L https://github.com/actions/runner/releases/download/v2.321.0/actions-runner-linux-x64-2.321.0.tar.gz
tar xzf ./actions-runner-linux-x64-2.321.0.tar.gz

# Configure & Install as background service
./config.sh --url https://github.com/YOUR_USERNAME/YOUR_REPO --token YOUR_RUNNER_TOKEN
sudo ./svc.sh install
sudo ./svc.sh start
```

3. **Workflow file (`.github/workflows/deploy.yml`)**:
```yaml
name: Auto Deploy Full-Stack to Ubuntu Server

on:
  push:
    branches: [ "main" ]

jobs:
  deploy:
    runs-on: self-hosted
    steps:
      - name: Checkout Repository
        uses: actions/checkout@v4

      - name: Build Spring Boot Backend
        working-directory: ./backend
        run: |
          mvn clean package -DskipTests
          cp target/*.jar /var/www/backend/app.jar
          sudo systemctl restart spring-app.service

      - name: Build Angular Frontend
        working-directory: ./frontend
        run: |
          npm ci
          npm run build -- --configuration production
          rm -rf /var/www/frontend/*
          cp -r dist/*/browser/* /var/www/frontend/ 2>/dev/null || cp -r dist/*/* /var/www/frontend/
          sudo systemctl reload nginx
```

---

## 8. Quick Troubleshooting & Verification Commands

| Issue / Check | Diagnostic & Fix Command |
| :--- | :--- |
| **Check all running services** | `sudo systemctl status spring-app nginx postgresql` |
| **Check Port 4200 & 8585** | `sudo ss -tulpn \| grep -E '4200\|8585'` |
| **Test HL7 / TCP Port 2575** | `nc -zv 192.168.0.129 2575` |
| **View live Spring Boot logs** | `tail -f /var/log/lims/backend.log /var/log/lims/backend-error.log` |
| **403 CORS Error on Real IP** | Verify `:4200` is included in `CORS_ALLOWED_ORIGINS` in `/var/www/backend/.env` & restart `spring-app` |
| **Reload Nginx after config edit** | `sudo nginx -t && sudo systemctl reload nginx` |

## 9. দ্রুত ট্রাবলশুটিং চিট-শিট (Troubleshooting Cheat-Sheet)

* **লোকাল ব্রাউজারে `http://192.168.1.108:4200` না খুললে:**
  ```bash
  sudo ufw allow 4200/tcp
  sudo systemctl restart angular-nginx.service
  curl -I http://localhost:4200
  ```
* **Spring Boot রান হচ্ছে কিনা বা এরর দেখতে:**
  ```bash
  sudo systemctl status spring-app.service
  sudo journalctl -u spring-app.service -n 50 --no-pager
  ```
* **`403 Forbidden` / CORS এরর আসলে:**
  `/var/www/backend/.env` ফাইলে `CORS_ALLOWED_ORIGINS`-এর ভেতর আপনার বর্তমান Ngrok URL (`https://...`) সঠিকভাবে যোগ করা আছে কিনা চেক করে `sudo systemctl restart spring-app.service` দিন।
* **`502 Bad Gateway` দেখালে:**
  Spring Boot পোর্ট `8080`-এ চালু আছে কিনা তা `sudo ss -tulpn | grep 8080` দিয়ে চেক করুন।
* **অন্য নতুন GitHub Repository-তে রানার সুইচ করতে চাইলে:**
  ```bash
  cd ~/actions-runner
  sudo ./svc.sh stop
  sudo ./svc.sh uninstall
  ./config.sh remove --token OLD_REMOVE_TOKEN
  ./config.sh --url https://github.com/YOUR_USERNAME/NEW_REPO --token NEW_TOKEN
  sudo ./svc.sh install
  sudo ./svc.sh start
  ```
