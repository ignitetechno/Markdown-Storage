# Ubuntu Server Full-Stack Production & Auto-Deploy Setup Guide

এই গাইডটি অনুসরণ করে আপনি একটি Ubuntu Server-এ (যেমন CasaOS যুক্ত সার্ভার) কোনো ধরনের পাবলিক আইপি (Public IP) ছাড়াই **Spring Boot (Backend)**, **Angular (Frontend)**, **PostgreSQL**, **Nginx**, **Ngrok**, এবং **GitHub Actions Self-Hosted Runner** দিয়ে সম্পূর্ণ অটোমেটেড প্রোডাকশন এনভায়রনমেন্ট সেটআপ করতে পারবেন।

---

## ১. আর্কিটেকচার ও পোর্ট ম্যাপ (Architecture & Port Map)

CasaOS ডিফল্টভাবে পোর্ট `80` ব্যবহার করে। তাই কোনো কনফ্লিক্ট এড়াতে নিচের পোর্ট ম্যাপিং ব্যবহার করা হয়েছে:

| সার্ভিস / কম্পোনেন্ট | পোর্ট / লোকেশন | বিবরণ |
| :--- | :--- | :--- |
| **CasaOS Dashboard** | `80` (Default) | সিস্টেম Nginx-এ চলবে (অপরিবর্তিত) |
| **Angular Frontend (Nginx)** | `4200` | আলাদা `angular-nginx.service` হিসেবে চলবে ও `/api` রিকোয়েস্ট ব্যাকএন্ডে পাঠাবে |
| **Spring Boot Backend** | `8080` | `spring-app.service` হিসেবে ব্যাকগ্রাউন্ডে চলবে |
| **PostgreSQL Database** | `5432` | লোকাল প্রোডাকশন ডাটাবেস (`lims_prod`) |
| **Ngrok Tunnel** | `4200` -> Public URL | লোকাল পোর্ট `4200`-কে স্ট্যাটিক ডোমেইনের মাধ্যমে ইন্টারনেটে প্রকাশ করবে |

---

## ২. সার্ভার প্রিপারেশন ও প্যাকেজ ইনস্টলেশন

সার্ভারে SSH দিয়ে লগইন করে নিচের কমান্ডগুলো চালান:

```bash
# ১. সিস্টেম আপডেট ও প্রয়োজনীয় টুলস ইনস্টল
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl wget git unzip ufw nginx postgresql postgresql-contrib

# ২. Java 21 এবং Maven ইনস্টল
sudo apt install -y openjdk-21-jdk maven
java -version
mvn -version

# ৩. Node.js 20 LTS ইনস্টল (Angular বিল্ডের জন্য)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
node -v
npm -v
```

### ফায়ারওয়াল (UFW) কনফিগারেশন
লোকাল নেটওয়ার্ক থেকে পোর্ট `4200` এবং SSH অ্যাক্সেস চালু রাখতে:

```bash
sudo ufw allow OpenSSH
sudo ufw allow 4200/tcp
sudo ufw --force enable
sudo ufw status
```

---

## ৩. PostgreSQL প্রোডাকশন ডাটাবেস সেটআপ

```bash
# PostgreSQL শেল-এ প্রবেশ করুন
sudo -u postgres psql
```

PostgreSQL শেল-এর ভেতরে নিচের SQL কমান্ডগুলো রান করুন (পাসওয়ার্ড পরিবর্তন করে নেবেন):

```sql
CREATE DATABASE lims_prod;
CREATE USER lims_user WITH ENCRYPTED PASSWORD 'StrongPassword@2026';
GRANT ALL PRIVILEGES ON DATABASE lims_prod TO lims_user;
\c lims_prod
GRANT ALL ON SCHEMA public TO lims_user;
\q
```

---

## ৪. ডিরেক্টরি স্ট্রাকচার ও প্রোডাকশন `.env` ফাইল

অ্যাপ্লিকেশনের ফাইলগুলো রাখার জন্য `/var/www` ডিরেক্টরি প্রস্তুত করুন:

```bash
sudo mkdir -p /var/www/backend
sudo mkdir -p /var/www/frontend
sudo chown -R $USER:$USER /var/www
```

এবার ব্যাকএন্ডের জন্য প্রোডাকশন `.env` ফাইল তৈরি করুন:

```bash
nano /var/www/backend/.env
```

নিচের কনফিগারেশনটি পেস্ট করুন (`Ctrl+O`, `Enter`, এবং `Ctrl+X` দিয়ে সেভ করুন):

```env
SERVER_PORT=8080
SPRING_PROFILES_ACTIVE=prod

# Database Configuration
DB_URL=jdbc:postgresql://localhost:5432/lims_prod
DB_USERNAME=lims_user
DB_PASSWORD=StrongPassword@2026

# Security & CORS (আপনার Ngrok ডোমেইন ও লোকাল আইপি দিন)
JWT_SECRET=YourSuperSecretJwtKeyMinimum32CharactersLong2026
CORS_ALLOWED_ORIGINS=http://localhost:4200,http://192.168.1.108:4200,https://your-static-domain.ngrok-free.app
```

---

## ৫. Spring Boot Systemd সার্ভিস তৈরি

Spring Boot অ্যাপ্লিকেশনটি যেন সার্ভার রিস্টার্ট হলেও অটোমেটিক চালু হয়, সেজন্য একটি `systemd` সার্ভিস তৈরি করুন:

```bash
sudo nano /etc/systemd/system/spring-app.service
```

নিচের কোডটি পেস্ট করুন (`ubuntu` এর জায়গায় আপনার সার্ভারের ইউজারনেম দিন):

```ini
[Unit]
Description=Spring Boot LIMS Backend Service
After=network.target postgresql.service

[Service]
User=ubuntu
WorkingDirectory=/var/www/backend
EnvironmentFile=/var/www/backend/.env
ExecStart=/usr/bin/java -Xms512m -Xmx1024m -jar /var/www/backend/app.jar
SuccessExitStatus=143
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

সার্ভিসটি এনাবল করুন:

```bash
sudo systemctl daemon-reload
sudo systemctl enable spring-app.service
```

---

## ৬. Angular-এর জন্য আলাদা Nginx সার্ভিস (Port 4200)

CasaOS-এর পোর্ট `80` যাতে ডিস্টার্ব না হয়, সেজন্য Angular-এর জন্য আলাদা Nginx কনফিগারেশন ও সার্ভিস তৈরি করা হচ্ছে:

```bash
sudo nano /etc/nginx/angular-4200.conf
```

নিচের কনফিগারেশনটি পেস্ট করুন:

```nginx
worker_processes auto;
pid /run/angular-nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;
    keepalive_timeout 65;

    # Gzip Compression
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;

    server {
        listen 4200;
        server_name _;

        root /var/www/frontend;
        index index.html;

        # Angular SPA Routing
        location / {
            try_files $uri $uri/ /index.html;
        }

        # Reverse Proxy to Spring Boot Backend
        location /api/ {
            proxy_pass http://127.0.0.1:8080/api/;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection 'upgrade';
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_cache_bypass $http_upgrade;
        }
    }
}
```

কনফিগারেশন টেস্ট করুন এবং আলাদা `systemd` সার্ভিস তৈরি করুন:

```bash
sudo nginx -t -c /etc/nginx/angular-4200.conf
sudo nano /etc/systemd/system/angular-nginx.service
```

সার্ভিস ফাইলে নিচের কোডটি দিন:

```ini
[Unit]
Description=Custom Nginx Server for Angular on Port 4200
After=network.target

[Service]
Type=forking
PIDFile=/run/angular-nginx.pid
ExecStartPre=/usr/sbin/nginx -t -c /etc/nginx/angular-4200.conf
ExecStart=/usr/sbin/nginx -c /etc/nginx/angular-4200.conf
ExecReload=/usr/sbin/nginx -s reload -c /etc/nginx/angular-4200.conf
ExecStop=/bin/kill -s QUIT $MAINPID
PrivateTmp=true
Restart=always

[Install]
WantedBy=multi-user.target
```

সার্ভিসটি চালু ও এনাবল করুন:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now angular-nginx.service
sudo systemctl status angular-nginx.service
```

---

## ৭. Ngrok স্ট্যাটিক ডোমেইন সেটআপ (Public IP ছাড়া অ্যাক্সেস)

```bash
# ১. Ngrok ইনস্টল
curl -sSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | sudo tee /etc/apt/sources.list.d/ngrok.list
sudo apt update && sudo apt install -y ngrok

# ২. Authtoken যুক্ত করুন (Ngrok ড্যাশবোর্ড থেকে প্রাপ্ত)
ngrok config add-authtoken YOUR_NGROK_AUTHTOKEN
```

ব্যাকগ্রাউন্ডে পোর্ট `4200`-কে স্ট্যাটিক ডোমেইনের সাথে চালানোর জন্য সার্ভিস তৈরি করুন:

```bash
sudo nano /etc/systemd/system/ngrok-tunnel.service
```

```ini
[Unit]
Description=Ngrok Tunnel for Port 4200
After=network.target angular-nginx.service

[Service]
User=ubuntu
ExecStart=/usr/local/bin/ngrok http --domain=your-static-domain.ngrok-free.app 4200
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now ngrok-tunnel.service
```

---

## ৮. GitHub Actions Self-Hosted Runner ও Auto-Deploy

### ধাপ ১: সার্ভারে Runner ইনস্টল
আপনার GitHub Repository -> **Settings** -> **Actions** -> **Runners** -> **New self-hosted runner** (Linux x64) এ গিয়ে দেখানো কমান্ডগুলো সার্ভারে রান করুন:

```bash
mkdir -p ~/actions-runner && cd ~/actions-runner
# GitHub থেকে পাওয়া curl এবং tar কমান্ড এখানে পেস্ট করুন
# এরপর কনফিগার করুন:
./config.sh --url https://github.com/YOUR_USERNAME/YOUR_REPO --token YOUR_TOKEN

# ব্যাকগ্রাউন্ড সার্ভিস হিসেবে ইনস্টল ও স্টার্ট করুন:
sudo ./svc.sh install
sudo ./svc.sh start
```

### ধাপ ২: Sudoers পারমিশন (পাসওয়ার্ড ছাড়া সার্ভিস রিস্টার্টের জন্য)
যাতে GitHub Actions পাসওয়ার্ড ছাড়াই Spring Boot রিস্টার্ট করতে পারে:

```bash
sudo visudo
```

একদম নিচে নিচের লাইনটি যোগ করুন (`ubuntu` এর জায়গায় আপনার ইউজারনেম দিন):

```text
ubuntu ALL=(ALL) NOPASSWD: /bin/systemctl restart spring-app.service, /bin/systemctl reload angular-nginx.service
```

### ধাপ ৩: `.github/workflows/deploy.yml` ফাইল
আপনার প্রজেক্টের রুটে `.github/workflows/deploy.yml` ফাইল তৈরি করে নিচের কোডটি রাখুন:

```yaml
name: Auto Deploy Full-Stack to Ubuntu Server

on:
  push:
    branches:
      - main

jobs:
  deploy:
    runs-on: self-hosted

    steps:
      - name: Checkout Repository
        uses: actions/checkout@v4

      - name: Set up JDK 21
        uses: actions/setup-java@v4
        with:
          java-version: '21'
          distribution: 'temurin'

      - name: Build Spring Boot Backend
        working-directory: ./backend
        run: mvn clean package -DskipTests

      - name: Deploy Backend JAR & Restart Service
        run: |
          cp ./backend/target/*.jar /var/www/backend/app.jar
          sudo systemctl restart spring-app.service

      - name: Set up Node.js 20
        uses: actions/setup-node@v4
        with:
          node-version: '20'

      - name: Build Angular Frontend
        working-directory: ./frontend
        run: |
          npm ci
          npm run build -- --configuration production

      - name: Deploy Frontend Files
        run: |
          rm -rf /var/www/frontend/*
          cp -r ./frontend/dist/*/browser/* /var/www/frontend/
          sudo systemctl reload angular-nginx.service
```

---

## ৯. দ্রুত ট্রাবলশুটিং চিট-শিট (Troubleshooting Cheat-Sheet)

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
