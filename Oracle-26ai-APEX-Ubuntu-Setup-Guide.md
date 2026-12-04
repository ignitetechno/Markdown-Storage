# Oracle Database 26ai Free + APEX + ORDS + SQL Developer Web Setup & Uninstall Guide (Docker YAML)

এই ডকুমেন্টেশনটি অনুসরণ করে যেকোনো **Ubuntu / Debian Linux** সার্ভারে `docker-compose.yml` ব্যবহার করে **Oracle Database 26ai Free**, **Oracle APEX (Latest)**, **ORDS** এবং **SQL Developer Web** স্থায়ীভাবে সেটআপ এবং প্রয়োজনে সম্পূর্ণভাবে আনইনস্টল করা যাবে।

---

## ১. সিস্টেম রিকোয়ারমেন্ট ও পূর্বশর্ত (Prerequisites)
* **OS:** Ubuntu 22.04 / 24.04 / 26.04 LTS (64-bit)
* **RAM:** সর্বনিম্ন 4 GB (8 GB হলে সবচেয়ে ভালো)
* **Disk Space:** সর্বনিম্ন 25 GB ফ্রি স্পেস

প্রথমে সার্ভারে `docker.io`, `docker-compose-v2`, `wget` এবং `unzip` ইনস্টল করুন:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 wget unzip
sudo systemctl enable --now docker
sudo systemctl enable --now containerd
```

---

## ২. প্রজেক্ট ফোল্ডার তৈরি ও পারমিশন সেটআপ
Oracle কন্টেইনারের ডিফল্ট ইউজার `oracle` (UID/GID `54321`)-এর জন্য ডাটা ও কনফিগারেশন ফোল্ডার তৈরি করুন:

```bash
mkdir -p ~/oracle-apex/oradata ~/oracle-apex/ords-config
sudo chown -R 54321:54321 ~/oracle-apex/oradata ~/oracle-apex/ords-config
cd ~/oracle-apex
```

---

## ৩. `docker-compose.yml` ফাইল তৈরি
নিচের স্ক্রিপ্টটি `healthcheck`, `depends_on`, এবং `volumes` সহ `docker-compose.yml` ফাইল তৈরি করবে।

*(নিচের `DB_PASS` ভেরিয়েবলে আপনার পছন্দমতো শক্তিশালী পাসওয়ার্ড দিন—যেমন: `StrongPass#2026`)*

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

## ৪. কন্টেইনার চালু করা ও ডাটাবেস রেডি হওয়া পর্যন্ত অপেক্ষা
```bash
cd ~/oracle-apex
sudo docker compose up -d
```

ডাটাবেস তৈরি হওয়ার লাইভ লগ দেখুন (প্রথমবার ৫–১০ মিনিট লাগবে):
```bash
sudo docker logs -f oracle-26ai
```
*(লগে **`DATABASE IS READY TO USE!`** লেখা দেখা গেলে **`Ctrl + C`** চাপুন। এরপর `sudo docker ps` দিয়ে নিশ্চিত হন `oracle-26ai` ও `oracle-ords` দুটিই `Up` অবস্থায় আছে।)*

---

## ৫. সর্বশেষ Oracle APEX ডাউনলোড ও ডাটাবেসে ইনস্টল

### ৫.১ APEX ডাউনলোড ও এক্সট্র্যাক্ট
```bash
cd ~/oracle-apex
APEX_URL=\$(echo "aHR0cHM6Ly9kb3dubG9hZC5vcmFjbGUuY29tL290bl9zb2Z0d2FyZS9hcGV4L2FwZXgtbGF0ZXN0LnppcA==" | base64 -d)
wget -O apex-latest.zip "\$APEX_URL"
unzip -q apex-latest.zip
sudo chown -R 54321:54321 ~/oracle-apex/apex
```

### ৫.২ `FREEPDB1` ডাটাবেসে APEX ইনস্টল (৫–৮ মিনিট সময় লাগবে)
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apexins.sql SYSAUX SYSAUX TEMP /i/
```

---

## ৬. APEX অ্যাডমিন পাসওয়ার্ড ও REST ইউজার কনফিগার

### ৬.১ `INTERNAL` ওয়ার্কস্পেসের `ADMIN` পাসওয়ার্ড সেট করুন
*(কমান্ডটি চালালে অ্যাডমিন ইমেইল ও নতুন ওয়েব লগইন পাসওয়ার্ড চাইবে)*
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm -it --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apxchpwd.sql
```

### ৬.২ APEX REST কনফিগার করুন
*(কমান্ডটি চালালে `APEX_LISTENER` এবং `APEX_REST_PUBLIC_USER`-এর জন্য পাসওয়ার্ড চাইবে—দুবার একই পাসওয়ার্ড দিয়ে এন্টার দিন)*
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))
DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d)

sudo docker run --rm -it --network container:oracle-26ai \
  -v ~/oracle-apex/apex:/apex -w /apex \
  "\$DB_IMG" \
  sqlplus "sys/\${MY_PWD}@localhost:1521/FREEPDB1" as sysdba @apex_rest_config.sql
```

### ৬.৩ `APEX_PUBLIC_USER` আনলক ও `INHERIT PRIVILEGES` প্রদান
```bash
MY_PWD=\$(grep "ORACLE_PWD=" ~/oracle-apex/docker-compose.yml | head -n 1 | cut -d'=' -f2 | tr -d \(' \r'\))

sudo docker exec -i oracle-26ai sqlplus -s / as sysdba << EOF
ALTER SESSION SET CONTAINER = FREEPDB1;
ALTER USER APEX_PUBLIC_USER IDENTIFIED BY "\${MY_PWD}" ACCOUNT UNLOCK;
GRANT INHERIT PRIVILEGES ON USER SYS TO ORDS_METADATA;
EOF
```

---

## ৭. স্ট্যাটিক ফাইল (`images`) কনফিগার ও ORDS রিস্টার্ট
```bash
sudo cp -r ~/oracle-apex/apex/images ~/oracle-apex/ords-config/apex-images
sudo chown -R 54321:54321 ~/oracle-apex/ords-config
sudo docker exec oracle-ords ords --config /etc/ords/config config set standalone.static.path /etc/ords/config/apex-images
sudo docker restart oracle-ords
```
*(ঐচ্ছিক: ইনস্টলেশন শেষে ডিস্ক স্পেস খালি করতে `rm -rf ~/oracle-apex/apex ~/oracle-apex/apex-latest.zip` চালাতে পারেন।)*

---

## ৮. SQL Developer Web অ্যাক্সেস এনাবল করা
যেকোনো ডাটাবেস স্কিমাকে (যেমন `ROBIUL` বা `IGNITE`) ব্রাউজার-ভিত্তিক **SQL Developer Web**-এ ব্যবহার করার জন্য নিচের কমান্ডটি চালান (`YOUR_SCHEMA` ও `your_schema` পরিবর্তন করে আপনার স্কিমার নাম দিন):

```bash
sudo docker exec -i oracle-26ai sqlplus -s / as sysdba << 'EOF'
ALTER SESSION SET CONTAINER = FREEPDB1;
BEGIN
  ORDS.ENABLE_SCHEMA(
    p_enabled             => TRUE,
    p_schema              => 'YOUR_SCHEMA',
    p_url_mapping_type    => 'BASE_PATH',
    p_url_mapping_pattern => 'your_schema',
    p_auto_rest_auth      => FALSE
  );
  COMMIT;
END;
/
EOF
```

---

## ৯. সার্ভার রিস্টার্ট অটো-স্টার্ট সার্ভিস (`systemd`) তৈরি
সার্ভার রিবুট হলে অটোমেটিক `docker compose up -d` চালানোর জন্য সার্ভিস সেটআপ করুন:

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

## ১০. ব্রাউজারে অ্যাক্সেস ও ম্যানেজমেন্ট কমান্ড

### ১. Oracle APEX লগইন
* **URL:** `http://<SERVER_IP>:8181/ords/apex`
* **Workspace:** `INTERNAL` (প্রথমবার লগইন করে নতুন Workspace তৈরি করতে)
* **Username:** `ADMIN`
* **Password:** ধাপ ৬.১-এ সেট করা পাসওয়ার্ড

### ২. SQL Developer Web লগইন
* **URL:** `http://<SERVER_IP>:8181/ords/sql-developer` *(অথবা `http://<SERVER_IP>:8181/ords/<your_schema>/_sdw/`)*
* **Username:** আপনার স্কিমার নাম (যেমন `ROBIUL`)
* **Password:** ওই স্কিমার পাসওয়ার্ড

### ৩. ডেস্কটপ SQL Developer কানেকশন তথ্য
* **Hostname:** `<SERVER_IP>`
* **Port:** `1521` (ফায়ারওয়ালে `sudo ufw allow 1521/tcp` ওপেন থাকতে হবে)
* **Service Name:** `FREEPDB1` *(SID নয়)*
* **Username / Password:** `SYS` (Role: `SYSDBA`) অথবা আপনার স্কিমা ইউজার

### ৪. দৈনন্দিন দরকারি কমান্ড
* **কন্টেইনার স্ট্যাটাস দেখা:** `sudo docker ps`
* **সার্ভিস স্টার্ট / স্টপ / রিস্টার্ট:**
  ```bash
  sudo systemctl start oracle-apex
  sudo systemctl stop oracle-apex
  sudo systemctl restart oracle-apex
  ```
* **ORDS লগ দেখা:** `sudo docker logs -f oracle-ords`
* **সম্পূর্ণ ব্যাকআপ নেওয়া:**
  ```bash
  sudo systemctl stop oracle-apex
  tar -czvf oracle-apex-backup-\$(date +%F).tar.gz ~/oracle-apex/oradata ~/oracle-apex/ords-config ~/oracle-apex/docker-compose.yml
  sudo systemctl start oracle-apex
  ```

---

## ১১. সম্পূর্ণ আনইনস্টল ও ক্লিনআপ (Full Uninstall)
সার্ভার থেকে **Oracle Database + APEX + ORDS** স্থায়ীভাবে মুছে ফেলতে নিচের ধাপগুলো অনুসরণ করুন *(সতর্কতা: এটি চালালে ডাটাবেসের সব ডাটা চিরতরে মুছে যাবে, তাই প্রয়োজন হলে আগে ব্যাকআপ নিয়ে নিন)*:

### ১১.১ অটো-স্টার্ট `systemd` সার্ভিস বন্ধ ও রিমুভ করুন
```bash
sudo systemctl stop oracle-apex.service
sudo systemctl disable oracle-apex.service
sudo rm -f /etc/systemd/system/oracle-apex.service
sudo systemctl daemon-reload
```

### ১১.২ কন্টেইনার, ভলিউম ও নেটওয়ার্ক মুছে ফেলুন
```bash
cd ~/oracle-apex
sudo docker compose down -v --remove-orphans
sudo docker volume prune -f
sudo docker network prune -f
```

### ১১.৩ লোকাল ডাটা ও কনফিগারেশন ফোল্ডার (`oradata`, `ords-config`) ডিলিট করুন
```bash
sudo rm -rf ~/oracle-apex
```

১১.৪ ডাউনলোড করা Docker ইমেজগুলো ডিলিট করুন (ডিস্ক স্পেস খালি করতে)

bash DB_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2UvZnJlZTpsYXRlc3Q=" | base64 -d) ORDS_IMG=\$(echo "Y29udGFpbmVyLXJlZ2lzdHJ5Lm9yYWNsZS5jb20vZGF0YWJhc2Uvb3JkczpsYXRlc3Q=" | base64 -d) sudo docker rmi "\$DB_IMG" "\$ORDS_IMG" 

১১.৫ সবকিছু সম্পূর্ণভাবে মুছে গেছে কি না যাচাই করুন

bash sudo docker ps -a sudo docker images sudo docker volume ls 

<FollowUp>
আপনি কি এই গাইডটি বা লিনাক্সের চিটশিটটি নিয়ে আর কোনো প্রশ্ন করতে চান, নাকি অন্য কোনো টপিক (যেমন **Docker কমান্ডস** বা **Nginx রিভার্স প্রক্সি**) নিয়ে আলোচনা শুরু করবেন?
</FollowUp>
