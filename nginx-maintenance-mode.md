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
    <title>System Under Maintenance</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-canvas: #f8fafc;
            --surface: #ffffff;
            --ink-primary: #0f172a;
            --ink-secondary: #475569;
            --ink-muted: #64748b;
            --border-subtle: #e2e8f0;
            --caution-amber: #f59e0b;
            --caution-gold: #fbbf24;
            --caution-dark: #1e293b;
            --caution-soft: #fffbeb;
            --caution-border: #fde68a;
        }

        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }

        body {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 24px;
            color: var(--ink-primary);
            background-color: var(--bg-canvas);
            position: relative;
            overflow: hidden;
        }

        /* Animated subtle caution stripe background */
        .caution-bg {
            position: fixed;
            inset: -64px;
            background-image: repeating-linear-gradient(
                -45deg,
                rgba(245, 158, 11, 0.055),
                rgba(245, 158, 11, 0.055) 16px,
                transparent 16px,
                transparent 32px
            );
            animation: driftStripes 18s linear infinite;
            pointer-events: none;
            z-index: 0;
        }

        /* Soft radial focus mask so text stays crisp */
        .bg-vignette {
            position: fixed;
            inset: 0;
            background: radial-gradient(circle at center, rgba(248, 250, 252, 0.78) 0%, rgba(248, 250, 252, 0.12) 100%);
            pointer-events: none;
            z-index: 1;
        }

        /* Animated top & bottom hazard rails */
        .hazard-rail {
            position: fixed;
            left: 0;
            right: 0;
            height: 8px;
            z-index: 10;
            overflow: hidden;
            background: var(--caution-dark);
        }

        .hazard-rail::before {
            content: '';
            position: absolute;
            inset: 0;
            width: 200%;
            background: repeating-linear-gradient(
                -45deg,
                var(--caution-gold),
                var(--caution-gold) 16px,
                var(--caution-dark) 16px,
                var(--caution-dark) 32px
            );
            animation: railSlide 6s linear infinite;
        }

        .hazard-rail.top { top: 0; }
        .hazard-rail.bottom { bottom: 0; animation-direction: reverse; }
        .hazard-rail.bottom::before { animation-direction: reverse; }

        .card {
            position: relative;
            z-index: 2;
            width: 100%;
            max-width: 540px;
            background: var(--surface);
            border: 1px solid var(--border-subtle);
            border-radius: 22px;
            overflow: hidden;
            box-shadow:
                0 24px 48px -16px rgba(15, 23, 42, 0.10),
                0 4px 14px -2px rgba(15, 23, 42, 0.04);
            opacity: 0;
            transform: translateY(18px) scale(0.99);
            animation: cardEnter 0.65s cubic-bezier(0.16, 1, 0.3, 1) forwards;
        }

        .card-header-strip {
            height: 6px;
            width: 100%;
            background: repeating-linear-gradient(
                -45deg,
                var(--caution-amber),
                var(--caution-amber) 12px,
                var(--caution-dark) 12px,
                var(--caution-dark) 24px
            );
        }

        .card-content {
            padding: 40px 36px 34px;
            text-align: center;
        }

        .icon-stage {
            position: relative;
            width: 74px;
            height: 74px;
            margin: 0 auto 22px;
            border-radius: 20px;
            background: var(--caution-soft);
            border: 1.5px solid var(--caution-border);
            display: flex;
            align-items: center;
            justify-content: center;
            animation: gentleFloat 3.6s ease-in-out infinite;
        }

        .icon-stage::after {
            content: '';
            position: absolute;
            inset: -6px;
            border-radius: 24px;
            border: 1.5px solid rgba(245, 158, 11, 0.35);
            animation: ringExpand 2.4s cubic-bezier(0.16, 1, 0.3, 1) infinite;
            pointer-events: none;
        }

        .icon-stage svg {
            width: 36px;
            height: 36px;
            color: #d97706;
        }

        .status-pill {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 6px 14px;
            border-radius: 999px;
            background: var(--caution-soft);
            border: 1px solid var(--caution-border);
            color: #b45309;
            font-size: 11.5px;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-bottom: 16px;
        }

        .beacon {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: var(--caution-amber);
            box-shadow: 0 0 0 0 rgba(245, 158, 11, 0.65);
            animation: beaconPulse 2s infinite;
        }

        h1 {
            font-size: 28px;
            font-weight: 800;
            letter-spacing: -0.025em;
            color: var(--ink-primary);
            margin-bottom: 12px;
        }

        .description {
            font-size: 15.5px;
            line-height: 1.7;
            color: var(--ink-secondary);
            max-width: 440px;
            margin: 0 auto 28px;
        }

        /* Animated work progress bar */
        .progress-track {
            width: 100%;
            height: 6px;
            background: #f1f5f9;
            border-radius: 999px;
            overflow: hidden;
            margin-bottom: 24px;
            border: 1px solid #e2e8f0;
        }

        .progress-runner {
            height: 100%;
            width: 38%;
            border-radius: 999px;
            background: linear-gradient(90deg, #f59e0b, #d97706);
            animation: progressSweep 2.6s ease-in-out infinite;
        }

        .meta-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 12px;
            text-align: left;
        }

        .meta-card {
            background: #f8fafc;
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            padding: 14px 16px;
            transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease;
        }

        .meta-card:hover {
            transform: translateY(-2px);
            border-color: var(--caution-border);
            box-shadow: 0 8px 18px -8px rgba(245, 158, 11, 0.22);
        }

        .meta-label {
            font-size: 11.5px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: var(--ink-muted);
            margin-bottom: 5px;
        }

        .meta-value {
            font-family: 'JetBrains Mono', monospace;
            font-size: 14px;
            font-weight: 600;
            color: var(--ink-primary);
            display: flex;
            align-items: center;
            gap: 7px;
        }

        .meta-value .highlight {
            color: #b45309;
        }

        .card-footer {
            padding: 14px 36px;
            background: #f8fafc;
            border-top: 1px solid var(--border-subtle);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            font-size: 12.5px;
            color: var(--ink-muted);
        }

        .code-tag {
            font-family: 'JetBrains Mono', monospace;
            font-size: 12px;
            font-weight: 600;
            color: #b45309;
            background: var(--caution-soft);
            border: 1px solid var(--caution-border);
            padding: 3px 9px;
            border-radius: 6px;
        }

        @keyframes cardEnter {
            to {
                opacity: 1;
                transform: translateY(0) scale(1);
            }
        }

        @keyframes driftStripes {
            0% { transform: translate(0, 0); }
            100% { transform: translate(45.25px, 45.25px); }
        }

        @keyframes railSlide {
            0% { transform: translateX(0); }
            100% { transform: translateX(-45.25px); }
        }

        @keyframes gentleFloat {
            0%, 100% { transform: translateY(0); }
            50% { transform: translateY(-4px); }
        }

        @keyframes ringExpand {
            0% { transform: scale(0.95); opacity: 0.75; }
            100% { transform: scale(1.18); opacity: 0; }
        }

        @keyframes beaconPulse {
            0% { box-shadow: 0 0 0 0 rgba(245, 158, 11, 0.65); }
            70% { box-shadow: 0 0 0 8px rgba(245, 158, 11, 0); }
            100% { box-shadow: 0 0 0 0 rgba(245, 158, 11, 0); }
        }

        @keyframes progressSweep {
            0% { transform: translateX(-105%); width: 35%; }
            50% { transform: translateX(95%); width: 55%; }
            100% { transform: translateX(280%); width: 35%; }
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                animation: none !important;
                transition: none !important;
            }
            .card { opacity: 1; transform: none; }
        }

        @media (max-width: 520px) {
            .card-content { padding: 32px 22px 26px; }
            .card-footer { padding: 14px 22px; flex-direction: column; align-items: flex-start; }
            h1 { font-size: 23px; }
            .meta-grid { grid-template-columns: 1fr; }
        }
    </style>
</head>
<body>
    <div class="caution-bg"></div>
    <div class="bg-vignette"></div>

    <div class="hazard-rail top"></div>
    <div class="hazard-rail bottom"></div>

    <main class="card">
        <div class="card-header-strip"></div>
        <div class="card-content">
            <div class="icon-stage">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
            </div>

            <div class="status-pill">
                <span class="beacon"></span>
                Caution • Scheduled Maintenance
            </div>

            <h1>System Under Maintenance</h1>
            <p class="description">
                We are performing essential system upgrades and maintenance to improve reliability and performance. Thank you for your patience.
            </p>

            <div class="progress-track">
                <div class="progress-runner"></div>
            </div>

            <div class="meta-grid">
                <div class="meta-card">
                    <div class="meta-label">Estimated Window</div>
                    <div class="meta-value">
                        <svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#d97706" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                            <circle cx="12" cy="12" r="10"></circle>
                            <polyline points="12 6 12 12 16 14"></polyline>
                        </svg>
                        <span class="highlight">~20 Minutes</span>
                    </div>
                </div>
                <div class="meta-card">
                    <div class="meta-label">Current State</div>
                    <div class="meta-value">
                        <span>Upgrade Active</span>
                    </div>
                </div>
            </div>
        </div>

        <div class="card-footer">
            <span>Please refresh this page once maintenance completes.</span>
            <span class="code-tag">HTTP 503</span>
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
