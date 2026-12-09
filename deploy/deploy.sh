#!/usr/bin/env bash
# Idempotent deploy of Medialive CRM on Ubuntu.
# Does not modify /var/www/medialive or any nginx site except crm.medialive.ru.
set -euo pipefail
umask 077

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Запустите от root: sudo bash deploy/deploy.sh" >&2
  exit 1
fi

if [[ -d /var/www/medialive ]]; then
  echo "Сайт /var/www/medialive обнаружен и не будет изменён."
fi

DOMAIN="${DOMAIN:-crm.medialive.ru}"
APP_DIR="${APP_DIR:-/opt/ledops}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"

require() {
  if [[ -z "${!1:-}" ]]; then
    echo "Нужна переменная $1" >&2
    exit 1
  fi
}

if [[ ! -f "$APP_DIR/.env" ]]; then
  require SECRET_KEY
  require POSTGRES_PASSWORD
  require ADMIN_EMAIL
  require ADMIN_PASSWORD
  require ADMIN_FULL_NAME
  require CERTBOT_EMAIL
  if [[ "${#SECRET_KEY}" -lt 32 ]]; then
    echo "SECRET_KEY короче 32 символов" >&2
    exit 1
  fi
  if [[ "${#ADMIN_PASSWORD}" -lt 12 ]]; then
    echo "ADMIN_PASSWORD короче 12 символов" >&2
    exit 1
  fi
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl gnupg rsync nginx certbot

if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

install -d -m 0755 "$APP_DIR"
rsync -a --delete \
  --exclude .git --exclude .venv --exclude .env --exclude __pycache__ --exclude .pytest_cache \
  "$SRC"/ "$APP_DIR"/

if [[ ! -f "$APP_DIR/.env" ]]; then
  APP_DIR="$APP_DIR" python3 - << 'PY'
import os
from pathlib import Path
from urllib.parse import quote

password = os.environ["POSTGRES_PASSWORD"]
url = "postgresql+asyncpg://ledops:" + quote(password, safe="") + "@postgres:5432/ledops"
lines = {
    "APP_NAME": "Medialive",
    "ENVIRONMENT": "production",
    "SECRET_KEY": os.environ["SECRET_KEY"],
    "ACCESS_TOKEN_EXPIRE_MINUTES": "480",
    "POSTGRES_DB": "ledops",
    "POSTGRES_USER": "ledops",
    "POSTGRES_PASSWORD": password,
    "DATABASE_URL": url,
    "REDIS_URL": "redis://redis:6379/0",
    "BIND_ADDRESS": "127.0.0.1",
    "APP_PORT": "8010",
    "ADMIN_EMAIL": os.environ["ADMIN_EMAIL"],
    "ADMIN_PASSWORD": os.environ["ADMIN_PASSWORD"],
    "ADMIN_FULL_NAME": os.environ["ADMIN_FULL_NAME"],
    "SEED_DEMO": "0",
    "RADIST_COMPANY_ID": "207300",
    "RADIST_CONNECTION_MAX": "90867",
    "RADIST_CONNECTION_TELEGRAM": "90868",
    "XAI_BASE_URL": "https://api.x.ai/v1",
    "XAI_MODEL": "grok-4",
}
Path(os.environ["APP_DIR"], ".env").write_text(
    "\n".join(f"{key}={value}" for key, value in lines.items()) + "\n",
    encoding="utf-8",
)
PY
  chmod 600 "$APP_DIR/.env"
fi

cd "$APP_DIR"
docker compose -p ledops -f docker-compose.yml -f docker-compose.prod.yml up -d --build
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8010/health >/dev/null; then
    break
  fi
  sleep 2
done
curl -fsS http://127.0.0.1:8010/health
docker compose -p ledops -f docker-compose.yml -f docker-compose.prod.yml exec -T backend python -m app.seed

install -d -m 0755 /var/www/certbot
NGINX_SITE="/etc/nginx/sites-available/${DOMAIN}.conf"
if [[ ! -d /etc/nginx/sites-available ]]; then
  NGINX_SITE="/etc/nginx/conf.d/${DOMAIN}.conf"
fi

write_nginx() {
  local cert="$1"
  if [[ "$cert" == "yes" ]]; then
    cat > "$NGINX_SITE" << NGINX
server {
    listen 80;
    server_name ${DOMAIN};
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl;
    server_name ${DOMAIN};
    ssl_certificate /etc/letsencrypt/live/${DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    client_max_body_size 20m;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    location / {
        proxy_pass http://127.0.0.1:8010;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 120s;
    }
}
NGINX
  else
    cat > "$NGINX_SITE" << NGINX
server {
    listen 80;
    server_name ${DOMAIN};
    client_max_body_size 20m;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / {
        proxy_pass http://127.0.0.1:8010;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGINX
  fi
}

if [[ -d /etc/nginx/sites-enabled ]]; then
  ln -sfn "$NGINX_SITE" "/etc/nginx/sites-enabled/${DOMAIN}.conf"
fi

if [[ -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ]]; then
  write_nginx yes
else
  write_nginx no
fi
nginx -t
systemctl reload nginx

if [[ ! -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ]]; then
  if [[ -z "${CERTBOT_EMAIL:-}" ]]; then
    echo "Сертификата нет. Повторите запуск с CERTBOT_EMAIL, когда DNS ${DOMAIN} смотрит на сервер." >&2
  else
    certbot certonly --webroot -w /var/www/certbot -d "$DOMAIN" \
      --non-interactive --agree-tos -m "$CERTBOT_EMAIL" --keep-until-expiring
    write_nginx yes
    nginx -t
    systemctl reload nginx
  fi
fi

install -m 0644 "$SRC/deploy/ledops.service" /etc/systemd/system/ledops.service
systemctl daemon-reload
systemctl enable ledops.service
echo "Готово: https://${DOMAIN} (или http, если сертификат ещё не выпущен)."
