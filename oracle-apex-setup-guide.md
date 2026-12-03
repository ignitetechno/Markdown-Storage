# Oracle Database 26ai Free + Oracle APEX + ORDS Complete Installation Guide (Ubuntu Linux)

এই ডকুমেন্টেশনটি অনুসরণ করে যেকোনো **Ubuntu 22.04 / 24.04 / 26.04 LTS** সার্ভারে **Docker Compose**, **Persistent Volume**, **Healthcheck**, **Auto-Start `systemd` Service** এবং **Nginx Reverse Proxy (SSL)** সহ একটি পূর্ণাঙ্গ প্রোডাকশন-রেডি Oracle APEX সার্ভার তৈরি করা যাবে।

---

## ১. সিস্টেম রিকোয়ারমেন্ট (System Requirements)
* **OS:** Ubuntu 22.04 LTS বা তার পরবর্তী ভার্সন (64-bit)
* **RAM:** সর্বনিম্ন 4 GB (8 GB হলে সবচেয়ে ভালো পারফরম্যান্স পাওয়া যায়)
* **Storage:** সর্বনিম্ন 25 GB ফ্রি ডিস্ক স্পেস
* **Open Ports:** `80`, `443` (ওয়েব/HTTPS), `8181` (ORDS সরাসরি অ্যাক্সেস), `1521` (Oracle DB - শুধুমাত্র প্রয়োজন হলে)

---

## ২. প্রয়োজনীয় প্যাকেজ ইনস্টল (Prerequisites)
সার্ভারে লগইন করে সিস্টেম আপডেট করুন এবং Docker, Docker Compose V2, `wget` ও `unzip` ইনস্টল করুন:

```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y docker.io docker-compose-v2 wget unzip curl
sudo systemctl enable --now docker
sudo systemctl enable --now containerd
```

---

## ৩. প্রজেক্ট ফোল্ডার ও পারমিশন তৈরি
Oracle কন্টেইনারের ভেতরের ডিফল্ট ইউজার `oracle` এর UID ও GID হলো **`54321`**। ডাটাবেসের ডাটা এবং ORDS কনফিগারেশন স্থায়ীভাবে সেভ রাখার জন্য ফোল্ডার তৈরি করে সঠিক পারমিশন দিন:

```bash
mkdir -p ~/oracle-apex/oradata ~/oracle-apex/ords-config
sudo chown -R 54321:54321 ~/oracle-apex/oradata ~/oracle-apex/ords-config
cd ~/oracle-apex
```

---

## ৪. `docker-compose.yml` ফাইল তৈরি
নিচের স্ক্রিপ্টটি আপনার ডাটাবেস (`oracle-26ai`) এবং ORDS (`oracle-ords`) কন্টেইনারের জন্য কনফিগারেশন ফাইল তৈরি করবে। এখানে `healthcheck` যুক্ত করা হয়েছে যাতে ডাটাবেস পুরোপুরি রেডি হওয়ার পরই ORDS চালু হয় (এতে HTTP 500 বা মেটাডেটা করাপশন এরর হবে না)।

*(নিচের `DB_PASS` ভেরিয়েবলে আপনার পছন্দমতো শক্তিশালী পাসওয়ার্ড দিন—পাসওয়ার্ডে অন্তত ১টি বড় হাতের অক্ষর, ১টি ছোট হাতের অক্ষর, ১টি সংখ্যা এবং ১টি স্পেশাল ক্যারেক্টার থাকতে হবে, যেমন: `StrongPass#2026`)*

```bash
export DB_PASS="StrongPass#2026"
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)
ORDS_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2Uvb3JkczpsYXRlc3Q=" | base64 -d)

cat << EOF > ~/oracle-apex/docker-compose.yml
services:
  oracle-db:
    image: \${DB_IMG}
    container_name: oracle-26ai
    restart: unless-stopped
    ports:
      - "1521:1521"
    environment:
      - ORACLE_PWD=\${DB_PASS}
    volumes:
      - ./oradata:/opt/oracle/oradata
    healthcheck:
      test: ["CMD-SHELL", "echo 'SELECT 1 FROM DUAL;' | sqlplus -s / as sysdba | grep -q 1"]
      interval: 15s
      timeout: 10s
      retries: 10
      start_period: 30s

  oracle-ords:
    image: \${ORDS_IMG}
    container_name: oracle-ords
    restart: unless-stopped
    depends_on:
      oracle-db:
        condition: service_healthy
    ports:
      - "8181:8080"
    environment:
      - DBHOST=oracle-db
      - DBPORT=1521
      - DBSERVICENAME=FREEPDB1
      - ORACLE_PWD=\${DB_PASS}
      - ORACLE_USER_PWD=\${DB_PASS}
    volumes:
      - ./ords-config:/etc/ords/config
EOF
```

---

## ৫. ডাটাবেস ও ORDS কন্টেইনার চালু করা
```bash
cd ~/oracle-apex
sudo docker compose up -d
```

প্রথমবার ইমেজ ডাউনলোড ও ডাটাবেস তৈরি হতে ৫–১০ মিনিট সময় লাগবে। লাইভ লগ দেখতে নিচের কমান্ডটি চালান:
```bash
sudo docker logs -f oracle-26ai
```
*(লগে **`DATABASE IS READY TO USE!`** লেখা দেখা গেলে **`Ctrl + C`** চেপে লগ থেকে বের হয়ে আসুন।)*

---

## ৬. সর্বশেষ Oracle APEX ডাউনলোড ও ইনস্টল

### ৬.১ APEX জিপ ফাইল ডাউনলোড ও এক্সট্র্যাক্ট
```bash
cd ~/oracle-apex
APEX_URL=\$(echo "aHR0cHM6Ly9kb3dubG9hZC5vcmFjbGUuY29tL290bl9zb2Z0d2FyZS9hcGV4L2FwZXgtbGF0ZXN0LnppcA==" | base64 -d)
wget -O apex-latest.zip "\$APEX_URL"
unzip -q apex-latest.zip
sudo chown -R 54321:54321 ~/oracle-apex/apex
```

### ৬.২ Pluggable Database (`FREEPDB1`)-এ APEX ইনস্টল
এই ধাপটি সম্পন্ন হতে **৫ থেকে ৮ মিনিট** সময় নেবে:
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apexins.sql SYSAUX SYSAUX TEMP /i/
```

---

## ৭. APEX অ্যাডমিন পাসওয়ার্ড ও REST কনফিগারেশন

### ৭.১ `INTERNAL` ওয়ার্কস্পেসের `ADMIN` পাসওয়ার্ড সেট করুন
কমান্ডটি চালানোর পর আপনার অ্যাডমিন ইমেইল এবং ওয়েব লগইন পাসওয়ার্ড দিন:
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm -it --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apxchpwd.sql
```

### ৭.২ APEX REST সার্ভিস কনফিগার করুন
কমান্ডটি চালানোর পর `APEX_LISTENER` এবং `APEX_REST_PUBLIC_USER`-এর জন্য পাসওয়ার্ড চাইবে (দুবার একই পাসওয়ার্ড দিয়ে এন্টার চাপুন):
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm -it --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apex_rest_config.sql
```

### ৭.৩ `APEX_PUBLIC_USER` আনলক করুন
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))

sudo docker exec -i oracle-26ai sqlplus -s / as sysdba << EOF
ALTER SESSION SET CONTAINER = FREEPDB1;
ALTER USER APEX_PUBLIC_USER IDENTIFIED BY "\${MY_PWD}" ACCOUNT UNLOCK;
EOF
```

---

## ৮. স্ট্যাটিক ফাইল (`images`) কনফিগার ও ORDS রিস্টার্ট
APEX-এর CSS, JS এবং আইকন সঠিকভাবে লোড করার জন্য স্ট্যাটিক ইমেজগুলো ORDS-এ যুক্ত করুন:

```bash
sudo cp -r ~/oracle-apex/apex/images ~/oracle-apex/ords-config/apex-images
sudo chown -R 54321:54321 ~/oracle-apex/ords-config
sudo docker exec oracle-ords ords --config /etc/ords/config config set standalone.static.path /etc/ords/config/apex-images
sudo docker restart oracle-ords
```
*(ঐচ্ছিক: ডিস্ক স্পেস বাঁচাতে চাইলে ইনস্টলেশন শেষে `rm -rf ~/oracle-apex/apex ~/oracle-apex/apex-latest.zip` দিয়ে টেম্পোরারি ফাইল মুছে ফেলতে পারেন।)*

---

## ৯. সার্ভার রিবুট অটো-স্টার্ট সার্ভিস (`systemd`) তৈরি
সার্ভার রিস্টার্ট হলে যেন সঠিক ক্রমে ডাটাবেস ও ORDS অটোমেটিক চালু হয়, তার জন্য `oracle-apex.service` তৈরি করুন:

```bash
sudo tee /etc/systemd/system/oracle-apex.service > /dev/null << EOF
[Unit]
Description=Oracle Database 26ai and ORDS/APEX Stack
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=\${HOME}/oracle-apex
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable oracle-apex.service
```

---

## ১০. (ঐচ্ছিক) ডোমেইন ও ফ্রি SSL (HTTPS) সেটআপ (Nginx + Certbot)
আপনি যদি পোর্ট `:8181` ছাড়া সরাসরি ডোমেইন দিয়ে (যেমন `https://yourdomain.com`) চালাতে চান:

```bash
sudo apt-get install -y nginx certbot python3-certbot-nginx

sudo tee /etc/nginx/sites-available/oracle-apex > /dev/null << 'EOF'
server {
    listen 80;
    server_name ://yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8181;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        client_max_body_size 100M;
    }
}
EOF

sudo ln -s /etc/nginx/sites-available/oracle-apex /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d ://yourdomain.com
```

---

## ১১. লগইন ও দৈনন্দিন ম্যানেজমেন্ট কমান্ড

### অ্যাডমিন লগইন তথ্য
* **URL:** `http://<SERVER_IP>:8181/ords/apex`
* **Workspace:** `INTERNAL`
* **Username:** `ADMIN`
* **Password:** ধাপ ৭.১-এ সেট করা পাসওয়ার্ড

### গুরুত্বপূর্ণ কমান্ডসমূহ
* **কন্টেইনার স্ট্যাটাস দেখা:** `sudo docker ps`
* **পুরো স্ট্যাক স্টার্ট/স্টপ/রিস্টার্ট:**
  ```bash
  sudo systemctl start oracle-apex
  sudo systemctl stop oracle-apex
  sudo systemctl restart oracle-apex
  ```
* **ORDS লাইভ এরর লগ দেখা:** `sudo docker logs -f oracle-ords`
* **ডাটাবেস ব্যাকআপ নেওয়া:**
  ```bash
  sudo systemctl stop oracle-apex
  tar -czvf oracle-apex-backup-\$(date +%F).tar.gz ~/oracle-apex/oradata ~/oracle-apex/ords-config ~/oracle-apex/docker-compose.yml
  sudo systemctl start oracle-apex
  ```
