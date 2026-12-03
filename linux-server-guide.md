# Ubuntu Linux Server Management Complete Cheat Sheet (.md)

এই ডকুমেন্টটি সার্ভার ম্যানেজমেন্ট, ফাইল হ্যান্ডলিং, পারমিশন, নেটওয়ার্কিং, সার্ভিস কন্ট্রোল এবং ট্রাবলশুটিংয়ের জন্য একটি পূর্ণাঙ্গ রেফারেন্স গাইড।

---

## ১. ফাইল ও ফোল্ডার নেভিগেশন (Navigation)

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `pwd` | বর্তমানে কোন ফোল্ডারে (Directory) আছেন তা দেখায় | `pwd` |
| `ls` | বর্তমান ফোল্ডারের ফাইল ও ফোল্ডার লিস্ট দেখায় | `ls` |
| `ls -la` | লুকানো ফাইল (`.env`), সাইজ ও পারমিশনসহ বিস্তারিত লিস্ট | `ls -la` |
| `cd` | ফোল্ডার পরিবর্তন করা | `cd /var/www/html` |
| `cd ..` | এক ধাপ পেছনের (Parent) ফোল্ডারে যাওয়া | `cd ..` |
| `cd ~` | সরাসরি নিজের Home ফোল্ডারে ফিরে আসা | `cd ~` |
| `cd -` | ঠিক আগের ফোল্ডারে ফিরে যাওয়া | `cd -` |

---

## ২. ফাইল ও ফোল্ডার তৈরি, কপি, মুভ ও ডিলিট (File Operations)

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `mkdir` | নতুন ফোল্ডার তৈরি করা | `mkdir my_project` |
| `mkdir -p` | একসাথে ভেতরে ভেতরে একাধিক ফোল্ডার তৈরি | `mkdir -p app/config/logs` |
| `touch` | নতুন খালি ফাইল তৈরি করা | `touch notes.txt` |
| `cp` | ফাইল কপি করা | `cp file1.txt file2.txt` |
| `cp -r` | পুরো ফোল্ডার কপি করা | `cp -r folder1 folder2` |
| `mv` | ফাইল/ফোল্ডার মুভ বা রিনেম (Rename) করা | `mv old.txt new.txt` |
| `rm` | ফাইল ডিলিট করা | `rm test.txt` |
| `rm -rf` | ফোল্ডার ও তার ভেতরের সবকিছু ফোর্স ডিলিট (সাবধানে ব্যবহার করুন) | `rm -rf old_folder` |

---

## ৩. ফাইল পড়া, খোঁজা ও এডিট করা (Viewing, Searching & Editing)

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `cat` | ফাইলের সম্পূর্ণ লেখা একসাথে দেখা | `cat config.yml` |
| `less` | বড় ফাইল পেজ-বাই-পেজ পড়া (`q` চাপলে বের হয়) | `less /var/log/syslog` |
| `head -n 20` | ফাইলের প্রথম ২০ লাইন দেখা | `head -n 20 app.log` |
| `tail -n 50` | ফাইলের শেষের ৫০ লাইন দেখা | `tail -n 50 app.log` |
| `tail -f` | ফাইলের নতুন লেখা লাইভ দেখা (লগ মনিটরিং) | `tail -f access.log` |
| `grep` | ফাইলের ভেতর নির্দিষ্ট শব্দ বা এরর খোঁজা | `grep -i "error" app.log` |
| `find` | সার্ভারের ভেতর ফাইল বা ফোল্ডার খুঁজে বের করা | `find / -name "ords.war"` |
| `nano` | সহজ টার্মিনাল টেক্সট এডিটর | `nano docker-compose.yml` |

### `nano` এডিটরের জরুরি শর্টকাট:
* **Save (সেভ করা):** `Ctrl + O` চেপে `Enter` চাপুন
* **Exit (বের হওয়া):** `Ctrl + X` চাপুন
* **Search (শব্দ খোঁজা):** `Ctrl + W` চেপে শব্দ লিখে `Enter` দিন
* **Cut Line (পুরো লাইন কাটা):** `Ctrl + K`

---

## ৪. ইউজার ও পারমিশন ম্যানেজমেন্ট (Users & Permissions)

### ৪.১ পারমিশন বোঝা (`rwx`)
`ls -la` দিলে বাম পাশে `-rwxr-xr--` এমন লেখা দেখা যায়:
* **`r` (Read = 4):** ফাইল পড়া যাবে
* **`w` (Write = 2):** ফাইল এডিট বা ডিলিট করা যাবে
* **`x` (Execute = 1):** ফাইল/স্ক্রিপ্ট রান করা যাবে

### ৪.২ দরকারি পারমিশন ও ইউজার কমান্ড

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `sudo` | অ্যাডমিনিস্ট্রেটর (Root) পাওয়ারে কমান্ড চালানো | `sudo apt update` |
| `chmod 755` | ফাইল/ফোল্ডারের পারমিশন পরিবর্তন | `chmod 755 script.sh` |
| `chmod +x` | স্ক্রিপ্ট ফাইলকে Executable বানানো | `chmod +x backup.sh` |
| `chown` | ফাইল/ফোল্ডারের মালিকানা (Owner) পরিবর্তন | `sudo chown -R user:group folder/` |
| `whoami` | বর্তমানে কোন ইউজার হিসেবে লগইন আছেন তা দেখা | `whoami` |
| `passwd` | বর্তমান ইউজারের পাসওয়ার্ড পরিবর্তন | `passwd` |
| `adduser` | নতুন ইউজার তৈরি করা | `sudo adduser rahim` |

---

## ৫. সিস্টেম রিসোর্স ও প্রসেস মনিটরিং (System & Processes)

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `df -h` | হার্ডডিস্কের ফ্রি ও ব্যবহৃত জায়গা দেখা | `df -h` |
| `du -sh *` | বর্তমান ফোল্ডারের কোন ফাইল/ফোল্ডার কত জায়গা নিয়েছে তা দেখা | `du -sh *` |
| `free -h` | সার্ভারের RAM ও Swap মেমোরি দেখা | `free -h` |
| `top` / `htop` | লাইভ CPU ও RAM ব্যবহার দেখা (`q` চাপলে বের হয়) | `htop` |
| `uptime` | সার্ভার কতদিন ধরে একটানা চলছে তা দেখা | `uptime` |
| `ps aux` | সার্ভারে রানিং সব প্রসেসের লিস্ট দেখা | `ps aux \| grep java` |
| `kill -9 <PID>` | আটকে যাওয়া কোনো প্রসেস জোর করে বন্ধ করা | `kill -9 297607` |

---

## ৬. সার্ভিস ম্যানেজমেন্ট (`systemd`)
সার্ভারের ব্যাকগ্রাউন্ড সার্ভিস (যেমন: Docker, Nginx, MySQL, Oracle) কন্ট্রোল করার কমান্ড:

```bash
sudo systemctl status <service_name>    # সার্ভিস চলছে কি না চেক করা
sudo systemctl start <service_name>     # সার্ভিস চালু করা
sudo systemctl stop <service_name>      # সার্ভিস বন্ধ করা
sudo systemctl restart <service_name>   # সার্ভিস রিস্টার্ট করা
sudo systemctl enable <service_name>    # সার্ভার রিবুট হলে অটো-স্টার্ট চালু করা
sudo systemctl disable <service_name>   # অটো-স্টার্ট বন্ধ করা
sudo journalctl -u <service_name> -n 50 # সার্ভিসের এরর লগ দেখা
```

---

## ৭. নেটওয়ার্ক ও ফায়ারওয়াল (`UFW` & Ports)

| কমান্ড | কাজ কী | উদাহরণ |
| :--- | :--- | :--- |
| `hostname -I` | সার্ভারের লোকাল/পাবলিক IP দেখা | `hostname -I` |
| `curl ifconfig.me` | সার্ভারের পাবলিক IP চেক করা | `curl ifconfig.me` |
| `sudo ss -tulpn` | কোন কোন পোর্ট বর্তমানে ওপেন/লিসেন করছে তা দেখা | `sudo ss -tulpn \| grep 8080` |
| `curl -I <URL>` | কোনো ওয়েবসাইট বা লোকাল সার্ভিস কাজ করছে কি না চেক | `curl -I http://localhost:8181` |
| `ping` | নেটওয়ার্ক কানেকশন টেস্ট করা (`Ctrl+C` দিয়ে থামাতে হয়) | `ping google.com` |

### ফায়ারওয়াল (`UFW`) কমান্ডসমূহ:
```bash
sudo ufw status              # ফায়ারওয়াল স্ট্যাটাস দেখা
sudo ufw allow 22/tcp        # SSH পোর্ট ওপেন রাখা (খুবই জরুরি!)
sudo ufw allow 80,443/tcp    # HTTP ও HTTPS পোর্ট ওপেন করা
sudo ufw allow 8181/tcp      # কাস্টম পোর্ট (যেমন ORDS) ওপেন করা
sudo ufw delete allow 8181   # পোর্ট বন্ধ করা
sudo ufw enable              # ফায়ারওয়াল চালু করা
```

---

## ৮. সফটওয়্যার ইনস্টল ও আপডেট (`APT`)
```bash
sudo apt-get update                  # প্যাকেজ লিস্ট আপডেট করা
sudo apt-get upgrade -y              # ইনস্টল করা সফটওয়্যার আপডেট করা
sudo apt-get install -y <pkg_name>   # নতুন সফটওয়্যার ইনস্টল করা
sudo apt-get remove <pkg_name>       # সফটওয়্যার আনইনস্টল করা
sudo apt-get autoremove -y           # অপ্রয়োজনীয় পুরনো ফাইল পরিষ্কার করা
```

---

## ৯. ফাইল কম্প্রেস ও ব্যাকআপ (`tar` & `zip`)
```bash
# ফোল্ডার জিপ/ব্যাকআপ করা (.tar.gz)
tar -czvf backup.tar.gz /path/to/folder

# .tar.gz ফাইল আনজিপ করা
tar -xzvf backup.tar.gz

# .zip ফাইল তৈরি করা
zip -r archive.zip folder_name/

# .zip ফাইল আনজিপ করা
unzip archive.zip
```

---

## ১০. রিমোট ফাইল ট্রান্সফার ও SSH (`ssh` & `scp`)
```bash
# অন্য সার্ভারে SSH দিয়ে লগইন করা
ssh username@server_ip

# নিজের কম্পিউটার থেকে সার্ভারে ফাইল পাঠানো
scp local_file.txt username@server_ip:/home/username/

# সার্ভার থেকে নিজের কম্পিউটারে ফাইল ডাউনলোড করা
scp username@server_ip:/home/username/backup.tar.gz ./
```

---

## ১১. সার্ভার রিস্টার্ট ও শাটডাউন
```bash
sudo reboot          # সার্ভার রিস্টার্ট করা
sudo shutdown -h now # সার্ভার পুরোপুরি বন্ধ করা
```
