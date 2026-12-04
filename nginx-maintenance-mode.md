# Nginx Maintenance Mode Setup Guide (Ubuntu)

যেকোনো Ubuntu সার্ভারে Nginx ব্যবহার করে ওয়েব অ্যাপ্লিকেশন (Angular / React / Spring Boot) আপডেট বা শাটডাউনের সময় কাস্টম **System Maintenance Page** প্রদর্শনের সম্পূর্ণ গাইড।

---

## ১. কাস্টম `maintenance.html` পেজ তৈরি করুন

টার্মিনালে নিচের কমান্ডটি রান করে `/var/www/maintenance.html` ফাইলটি তৈরি করুন:

```bash
sudo tee /var/www/maintenance.html > /dev/null << 'EOF'
<!DOCTYPE html>
<html lang="bn">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Maintenance — System Upgrade</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Hind+Siliguri:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-canvas: #fafaf8;
            --surface: #ffffff;
            --surface-subtle: #f4f3ef;
            --ink-primary: #18181b;
            --ink-secondary: #52525b;
            --ink-muted: #71717a;
            --border-hairline: #e4e4e7;
            --accent: #0f766e;
            --accent-soft: #f0fdfa;
            --accent-border: #99f6e4;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: 'Plus Jakarta Sans', 'Hind Siliguri', sans-serif;
            background-color: var(--bg-canvas);
            background-image: radial-gradient(#d4d4d8 1px, transparent 1px);
            background-size: 24px 24px;
            color: var(--ink-primary);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 24px;
        }

        .wrapper {
            width: 100%;
            max-width: 540px;
            background: var(--surface);
            border: 1px solid var(--border-hairline);
            border-radius: 16px;
            box-shadow: 0 4px 24px -4px rgba(24, 24, 27, 0.06);
            overflow: hidden;
        }

        .top-bar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 16px 28px;
            border-bottom: 1px solid var(--border-hairline);
            background: var(--surface-subtle);
            font-size: 13px;
            color: var(--ink-muted);
        }

        .status-tag {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            padding: 4px 10px;
            border-radius: 999px;
            background: var(--accent-soft);
            border: 1px solid var(--accent-border);
            color: var(--accent);
            font-weight: 600;
            font-size: 12px;
        }

        .dot {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: var(--accent);
            animation: blink 1.8s ease-in-out infinite;
        }

        .content {
            padding: 36px 28px 32px;
        }

        .eyebrow {
            font-size: 12px;
            font-weight: 600;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: var(--accent);
            margin-bottom: 10px;
        }

        h1 {
            font-size: 28px;
            font-weight: 700;
            letter-spacing: -0.025em;
            line-height: 1.25;
            color: var(--ink-primary);
            margin-bottom: 14px;
        }

        .message {
            font-family: 'Hind Siliguri', sans-serif;
            font-size: 17px;
            line-height: 1.75;
            color: var(--ink-secondary);
            margin-bottom: 28px;
        }

        .meta-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 12px;
            padding-top: 20px;
            border-top: 1px solid var(--border-hairline);
        }

        .meta-box {
            background: var(--surface-subtle);
            border: 1px solid var(--border-hairline);
            border-radius: 10px;
            padding: 14px 16px;
        }

        .meta-label {
            font-size: 12px;
            color: var(--ink-muted);
            margin-bottom: 4px;
        }

        .meta-value {
            font-family: 'Hind Siliguri', sans-serif;
            font-size: 15px;
            font-weight: 600;
            color: var(--ink-primary);
        }

        .footer-note {
            padding: 14px 28px;
            background: var(--surface-subtle);
            border-top: 1px solid var(--border-hairline);
            font-family: 'Hind Siliguri', sans-serif;
            font-size: 13.5px;
            color: var(--ink-muted);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
        }

        @keyframes blink {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.35; }
        }

        @media (max-width: 500px) {
            .content { padding: 28px 20px 24px; }
            .top-bar, .footer-note { padding: 14px 20px; }
            h1 { font-size: 23px; }
            .meta-grid { grid-template-columns: 1fr; }
            .footer-note { flex-direction: column; align-items: flex-start; }
        }
    </style>
</head>
<body>
    <main class="wrapper">
        <div class="top-bar">
            <span>STATUS PAGE</span>
            <span class="status-tag">
                <span class="dot"></span>
                In Progress
            </span>
        </div>

        <div class="content">
            <div class="eyebrow">System Maintenance</div>
            <h1>সিস্টেম আপগ্রেডেশন চলছে</h1>
            <p class="message">
                আমাদের সিস্টেমের জরুরি আপগ্রেডেশন ও মেইনটেন্যান্সের কাজ চলছে। সাময়িক অসুবিধার জন্য আমরা আন্তরিকভাবে দুঃখিত।
            </p>

            <div class="meta-grid">
                <div class="meta-box">
                    <div class="meta-label">Estimated Duration</div>
                    <div class="meta-value">আনুমানিক ২০ মিনিট</div>
                </div>
                <div class="meta-box">
                    <div class="meta-label">Service Status</div>
                    <div class="meta-value">শীঘ্রই সচল হবে</div>
                </div>
            </div>
        </div>

        <div class="footer-note">
            <span>কাজ শেষ হলে পেজটি রিফ্রেশ করুন।</span>
            <span>HTTP 503</span>
        </div>
    </main>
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
