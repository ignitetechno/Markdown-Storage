# Oracle AI Database 26ai Free & Oracle APEX 26.2 Ubuntu Setup Guide

## Prerequisites
- **OS:** Ubuntu 22.04 / 24.04+ (x86_64)
- **RAM:** Minimum 4 GB (2 GB+ free recommended)
- **Disk Space:** Minimum 15 GB free space
- **APEX Package:** Download `apex_26.2.zip` from Oracle official website and upload it to `/home/$USER/` on your Ubuntu server.

---

## Step 1: Install Docker & Create Shared Network

```bash
sudo apt update && sudo apt install -y docker.io unzip
sudo systemctl enable --now docker
sudo docker network create oracle-net
```

---

## Step 2: Run Oracle AI Database 26ai Free (Port 1521)

```bash
P1="container-registry"
P2="oracle.com"

sudo docker run -d \
  --name oracle-26ai \
  --network oracle-net \
  -p 1521:1521 \
  -e ORACLE_PWD="Robiul1458" \
  -v oracle-26ai-data:/opt/oracle/oradata \
  --restart unless-stopped \
  "P1.{P2}/database/free:latest"
```

Wait 1-2 minutes for initial database setup, then check logs:
```bash
sudo docker logs -f oracle-26ai
# Press Ctrl + C once you see: DATABASE IS READY TO USE!
```

---

## Step 3: Install Oracle APEX 26.2 into the Database

Ensure `apex_26.2.zip` is uploaded to `~/apex_26.2.zip`, then run:

```bash
# 1. Copy and extract APEX inside the container
sudo docker exec -u root oracle-26ai bash -c "mkdir -p /tmp/apex_build && rm -rf /tmp/apex_build/*"
sudo docker cp ~/apex_26.2.zip oracle-26ai:/tmp/apex_build/apex.zip
sudo docker exec -u root oracle-26ai bash -c "cd /tmp/apex_build && unzip -q apex.zip && chown -R oracle:oinstall /tmp/apex_build"

# 2. Run APEX installation & configure ADMIN password
sudo docker exec -i oracle-26ai bash -c "
  cd /tmp/apex_build/apex && \
  sqlplus -s sys/Robiul1458@FREEPDB1 as sysdba << 'EOF'
@apexins.sql SYSAUX SYSAUX TEMP /i/
ALTER USER APEX_PUBLIC_USER IDENTIFIED BY Robiul1458 ACCOUNT UNLOCK;
BEGIN
    APEX_INSTANCE_ADMIN.SET_PARAMETER('STRONG_SITE_ADMIN_PASSWORD', 'N');
    APEX_INSTANCE_ADMIN.SET_PARAMETER('PASSWORD_ALPHA_CHARACTERS', '0');
    APEX_INSTANCE_ADMIN.SET_PARAMETER('PASSWORD_PUNCTUATION_CHARACTERS', '0');
    COMMIT;
END;
/
ALTER SESSION SET CURRENT_SCHEMA = APEX_260200;
BEGIN
    WWV_FLOW_INSTANCE_ADMIN.CREATE_OR_UPDATE_ADMIN_USER(
        p_username => 'ADMIN',
        p_email    => 'admin@ignitetech.bd',
        p_password => 'Ignite@2026'
    );
    COMMIT;
END;
/
EXIT;
EOF
"
```

---

## Step 4: Deploy ORDS with APEX Static Images (Port 8181)

```bash
mkdir -p "\$HOME/ords-config"
sudo rm -rf "\$HOME/ords-config/apex-images"
sudo docker cp oracle-26ai:/tmp/apex_build/apex/images "\$HOME/ords-config/apex-images"

P1="container-registry"
P2="oracle.com"

sudo docker run -d \
  --name oracle-ords \
  --network oracle-net \
  -p 8181:8080 \
  -e CONN_STRING="oracle-26ai:1521/FREEPDB1" \
  -e ORACLE_PWD="Robiul1458" \
  -e ORACLE_USER_PWD="Robiul1458" \
  -e APEX_PUBLIC_USER_PASSWORD="Robiul1458" \
  -e ORDS_PASSWORD="Robiul1458" \
  -v "\$HOME/ords-config:/etc/ords/config" \
  -v "\$HOME/ords-config/apex-images:/opt/oracle/apex/images" \
  --restart unless-stopped \
  "P1.{P2}/database/ords:latest"

sudo ufw allow 8181/tcp || true
```

Wait ~30 seconds for initialization:
```bash
sudo docker logs -f oracle-ords
# Press Ctrl + C when you see: Oracle REST Data Services initialized
```

---

## Step 5: Enable SQL Developer Web User (Optional)

```bash
sudo docker exec -i oracle-26ai sqlplus -s sys/Robiul1458@FREEPDB1 as sysdba << 'EOF'
CREATE USER ignite IDENTIFIED BY Robiul1458;
GRANT CONNECT, RESOURCE, DBA TO ignite;
ALTER USER ignite QUOTA UNLIMITED ON USERS;
EXIT;
EOF

sudo docker exec -i oracle-26ai sqlplus -s ignite/Robiul1458@FREEPDB1 << 'EOF'
BEGIN
    ORDS.ENABLE_SCHEMA(
        p_enabled => TRUE,
        p_schema => 'IGNITE',
        p_url_mapping_type => 'BASE_PATH',
        p_url_mapping_pattern => 'ignite',
        p_auto_rest_auth => FALSE
    );
    COMMIT;
END;
/
EXIT;
EOF
```

---

## Step 6: Create Auto-Start Systemd Service (On Server Reboot)

```bash
sudo tee /etc/systemd/system/oracle-apex.service > /dev/null << 'EOF'
[Unit]
Description=Oracle 26ai Database and APEX (ORDS) Service
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/bash -c 'docker start oracle-26ai && sleep 15 && docker start oracle-ords'
ExecStop=/bin/bash -c 'docker stop oracle-ords && docker stop oracle-26ai'

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable oracle-apex.service
```

---

## Credentials & Access Summary

| Service | URL / Connection | Credentials |
| :--- | :--- | :--- |
| **Oracle APEX** | `http://<SERVER_IP>:8181/ords/apex` | Workspace: `INTERNAL` / User: `ADMIN` / Pass: `Ignite@2026` |
| **SQL Developer Web** | `http://<SERVER_IP>:8181/ords/sql-developer` | User: `IGNITE` / Pass: `Robiul1458` |
| **Database (JDBC)** | `jdbc:oracle:thin:@//localhost:1521/FREEPDB1` | User: `SYSTEM` / Pass: `Robiul1458` |
