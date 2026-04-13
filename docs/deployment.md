# Deployment Guide

## Local Development

```bash
git clone https://github.com/turnkey-ai/turnkey.git
cd turnkey
pip install -e ".[dev]"
cp turnkey.example.yaml turnkey.yaml
# Edit turnkey.yaml with your credentials
turnkey init
turnkey start
```

## Docker

```bash
# Copy and configure
cp turnkey.example.yaml turnkey.yaml
cp .env.example .env
# Edit both files

# Start
docker compose up -d

# View logs
docker compose logs -f
```

## VPS Deployment (Production)

### 1. Server Setup

A $10/month VPS (2 CPU, 2GB RAM) handles the full 7-agent setup comfortably.

```bash
# Create a dedicated user
sudo useradd -m -s /bin/bash turnkey
sudo su - turnkey

# Clone the repo
git clone https://github.com/turnkey-ai/turnkey.git
cd turnkey
pip install -e .
```

### 2. Systemd Service

```ini
# /etc/systemd/system/turnkey.service
[Unit]
Description=Turnkey AI Operations Platform
After=network.target

[Service]
Type=simple
User=turnkey
WorkingDirectory=/home/turnkey/turnkey
ExecStart=/home/turnkey/.local/bin/turnkey start
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable turnkey
sudo systemctl start turnkey
```

### 3. Cron Jobs

```bash
crontab -e
```

```cron
# Intelligence passes (adjust times to your timezone)
30 11 * * 1-5  cd /home/turnkey/turnkey && python scripts/intelligence_pass.py --morning
0  17 * * 1-5  cd /home/turnkey/turnkey && python scripts/intelligence_pass.py --midday
45 20 * * 1-5  cd /home/turnkey/turnkey && python scripts/intelligence_pass.py --eod
0  20 * * 5    cd /home/turnkey/turnkey && python scripts/intelligence_pass.py --weekly

# Nightly save (end of day)
55 3  * * *    cd /home/turnkey/turnkey && python scripts/nightly_save.py

# Daily maintenance (morning)
0  12 * * *    cd /home/turnkey/turnkey && python scripts/maintenance.py
```

### 4. Webhook Exposure (Optional)

If your CRM or pipeline tool sends webhooks, expose them via nginx:

```nginx
server {
    listen 443 ssl;
    server_name webhooks.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/yourdomain.com/privkey.pem;

    location /pipeline-webhook {
        proxy_pass http://127.0.0.1:7753;
    }

    location /offer-webhook {
        proxy_pass http://127.0.0.1:7751;
    }
}
```

### 5. Private Networking (Recommended)

For internal services (CRM session refresh, command center), use Tailscale:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

This gives your VPS a private IP accessible only from your network.

## Backups

### Nightly Database Backup

```bash
#!/bin/bash
# /home/turnkey/turnkey/scripts/backup.sh
BACKUP_DIR="/home/turnkey/backups/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

cp data/turnkey.db "$BACKUP_DIR/"
cp data/tracking.db "$BACKUP_DIR/"
cp turnkey.yaml "$BACKUP_DIR/"
cp data/events.jsonl "$BACKUP_DIR/" 2>/dev/null

# Keep 30 days of backups
find /home/turnkey/backups -maxdepth 1 -mtime +30 -exec rm -rf {} \;
```

```cron
0 6 * * *  /bin/bash /home/turnkey/turnkey/scripts/backup.sh
```

## Cost Estimates

| Component | Cost |
|-----------|------|
| VPS (2 CPU, 2GB) | $10-20/mo |
| LLM API (intelligence + agents) | $30-100/mo |
| CRM API | Usually included in CRM subscription |
| Monday.com API | Included in Pro plan |
| Discord bot | Free |
| **Total** | **$40-120/mo** |

Compare to a human transaction coordinator at $3,000-5,000/month.
