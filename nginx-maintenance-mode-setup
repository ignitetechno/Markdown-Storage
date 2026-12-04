# Nginx Maintenance Mode Setup Guide (Ubuntu)

যেকোনো Ubuntu সার্ভারে Nginx ব্যবহার করে ওয়েব অ্যাপ্লিকেশন (Angular / React / Spring Boot) আপডেট বা শাটডাউনের সময় কাস্টম **System Maintenance Page** প্রদর্শনের সম্পূর্ণ গাইড।

---

## ১. কাস্টম `maintenance.html` পেজ তৈরি করুন

টার্মিনালে নিচের কমান্ডটি রান করে `/var/www/maintenance.html` ফাইলটি তৈরি করুন:

```bash
sudo tee /var/www/maintenance.html > /dev/null << 'EOF'
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>System Maintenance</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f4f7f9;
            color: #333;
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            margin: 0;
        }
        .card {
            background: #ffffff;
            padding: 40px 50px;
            border-radius: 12px;
            box-shadow: 0 10px 25px rgba(0,0,0,0.08);
            text-align: center;
            max-width: 480px;
        }
        .icon { font-size: 50px; margin-bottom: 15px; }
        h1 { color: #1e293b; font-size: 24px; margin-bottom: 10px; }
        p { color: #64748b; font-size: 16px; line-height: 1.6; }
        .badge {
            display: inline-block;
            margin-top: 15px;
            padding: 8px 16px;
            background: #e0f2fe;
            color: #0284c7;
            font-weight: 600;
            border-radius: 20px;
            font-size: 14px;
        }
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

---

## ২. Nginx কনফিগারেশনে Maintenance Rule যুক্ত করুন

আপনার সাইটের Nginx কনফিগারেশন ফাইলে (যেমন `/etc/nginx/sites-available/myapp`) নিচের অংশগুলো যুক্ত করুন:

### ক. `server` ব্লকের ভেতরে Error Page হ্যান্ডলার যোগ করুন:
```nginx
    # 502, 503, 504 এরর হলে অটোমেটিক maintenance.html দেখাবে
    error_page 502 503 504 /maintenance.html;
    location = /maintenance.html {
        root /var/www;
        internal;
    }
```

### খ. প্রতিটি `location` ব্লকের শুরুতে ট্রিগার কন্ডিশন যোগ করুন:
```nginx
    location / {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        root /var/www/frontend;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        if (-f /var/www/maintenance.on) {
            return 503;
        }
        proxy_pass http://localhost:8585/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
```

### গ. কনফিগারেশন চেক ও Nginx রিলোড করুন:
```bash
sudo nginx -t && sudo systemctl reload nginx
```

---

## ৩. যেভাবে ১ সেকেন্ডে Maintenance Mode চালু ও বন্ধ করবেন

* **মেইনটেন্যান্স মোড চালু করতে (সাইট শাটডাউন বা আপডেটের সময়):**
  ```bash
  sudo touch /var/www/maintenance.on
  ```

* **মেইনটেন্যান্স মোড বন্ধ করতে (সাইট আবার লাইভ করতে):**
  ```bash
  sudo rm -f /var/www/maintenance.on
  ```

---

## ৪. ঐচ্ছিক: GitHub Actions (`deploy.yml`)-এ অটো-মেইনটেন্যান্স যুক্ত করা

ডিপ্লয়মেন্ট চলাকালীন অটোমেটিক মেইনটেন্যান্স পেজ দেখাতে চাইলে আপনার `deploy.yml`-এর শুরুতে ও শেষে নিচের কমান্ড দুটি ব্যবহার করতে পারেন:

```yaml
      - name: Enable Maintenance Mode
        run: sudo touch /var/www/maintenance.on

      # ... আপনার Build ও Deploy স্টেপগুলো এখানে থাকবে ...

      - name: Disable Maintenance Mode
        if: always()
        run: sudo rm -f /var/www/maintenance.on
```
*(নোট: `if: always()` দেওয়ার ফলে বিল্ড কোনো কারণে ফেইল হলেও সাইট আটকে থাকবে না, অটোমেটিক আবার লাইভ হয়ে যাবে।)*
