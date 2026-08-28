# Деплой `sunoai.space` рядом с существующим сайтом

Основной вариант ниже предполагает, что публичный Caddy уже установлен на VPS как systemd-сервис и обслуживает первый сайт. SunoStreamer не запускает второй публичный Caddy: frontend и API слушают только loopback VPS, а в существующий Caddy добавляется отдельный site block.

## 1. Проверить DNS и порты

```bash
dig +short A sunoai.space
ss -ltnp | grep -E ':(3100|8100|7900)\b' || true
```

При режиме Cloudflare **DNS only** команда должна вернуть `178.105.118.18`. При включённом **Proxied** она возвращает anycast-адреса Cloudflare — это ожидаемо. В таком случае в Cloudflare Dashboard проверьте, что запись `A` для `@` содержит origin IP `178.105.118.18`.

Для Cloudflare установите **SSL/TLS → Full (strict)** после получения Caddy-сертификата. Не используйте `Flexible`, иначе участок Cloudflare → VPS останется без корректного HTTPS и возможны циклические редиректы.

Если `3100` или `8100` заняты, выберите свободные порты и укажите их как `FRONTEND_PORT` / `API_PORT` в `.env` и в Caddyfile.

## 2. Скачать приложение

```bash
sudo mkdir -p /opt/sunoai
sudo chown "$USER":"$USER" /opt/sunoai
git clone https://github.com/sadsoulpro/sunoai.git /opt/sunoai
cd /opt/sunoai
cp .env.example .env
```

Сгенерировать отдельные production-секреты:

```bash
openssl rand -hex 32
openssl rand -base64 36
```

Отредактировать `.env`:

```dotenv
COMPOSE_PROJECT_NAME=sunoai
DOMAIN=sunoai.space
ADMIN_EMAIL=ваш-email
ADMIN_PASSWORD=длинный-уникальный-пароль
JWT_SECRET=результат-openssl-rand-hex-32
POSTGRES_DB=sunostreamer
POSTGRES_USER=sunostreamer
POSTGRES_PASSWORD=результат-openssl-rand-base64-36
COOKIE_SECURE=true
SUNO_AUTOMATION_MODE=mock
SUNO_BASE_URL=https://suno.com
SUNO_GENERATION_TIMEOUT_SECONDS=1200
BROWSER_HEADLESS=false
BROWSER_LOGIN_ONLY=false
NOVNC_PORT=7900
NEXT_PUBLIC_NOVNC_URL=http://localhost:7900/vnc.html?autoconnect=true&resize=scale
FRONTEND_PORT=3100
API_PORT=8100
```

Не копируйте локальный `.env` на сервер: создайте новые production-пароли.

## 3. Запустить Compose без второго Caddy

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
curl -fsS http://127.0.0.1:8100/api/health
curl -I http://127.0.0.1:3100
```

Production override помещает встроенный Caddy в неактивный профиль, поэтому он не занимает `80/443`. PostgreSQL и Redis наружу не публикуются.

## 4. Добавить второй сайт в существующий Caddy

Сохранить резервную копию и открыть текущий файл:

```bash
sudo cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.backup-$(date +%Y%m%d-%H%M%S)"
sudo nano /etc/caddy/Caddyfile
```

Не удаляя блок первого сайта, добавить блок из `deploy/Caddyfile.sunoai.space`:

```caddyfile
sunoai.space {
    encode zstd gzip

    handle /api/* {
        reverse_proxy 127.0.0.1:8100
    }

    handle {
        reverse_proxy 127.0.0.1:3100
    }

    header {
        X-Content-Type-Options nosniff
        X-Frame-Options DENY
        Referrer-Policy strict-origin-when-cross-origin
        -Server
    }
}
```

Проверить конфигурацию до reload:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
sudo systemctl status caddy --no-pager
curl -I https://sunoai.space
curl -fsS https://sunoai.space/api/health
```

Caddy автоматически запросит TLS-сертификат, если DNS указывает на VPS и входящие `80/tcp`, `443/tcp` разрешены.

## 5. Ручной вход в Suno

noVNC доступен только на `127.0.0.1:7900`. На локальном компьютере открыть SSH-туннель:

```bash
ssh -L 7900:127.0.0.1:7900 USER@178.105.118.18
```

На VPS временно задать в `.env`:

```dotenv
BROWSER_LOGIN_ONLY=true
SUNO_AUTOMATION_MODE=real
```

Перезапустить worker:

```bash
cd /opt/sunoai
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --force-recreate worker
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs -f worker
```

На локальном компьютере открыть `http://localhost:7900/vnc.html?autoconnect=true&resize=scale`, войти в Suno и полностью закрыть окно Chrome внутри noVNC. Worker продолжит работу с сохранённым профилем. После этого можно вернуть `BROWSER_LOGIN_ONLY=false` и пересоздать worker.

## 6. Обновление

```bash
cd /opt/sunoai
git pull --ff-only origin main
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
docker compose -f docker-compose.yml -f docker-compose.prod.yml logs --tail=200 api worker
```

Для резервной копии нужны PostgreSQL и Docker volume `sunoai_app_data`. Не запускайте два worker одновременно с одним Chromium profile.

## Если существующий Caddy работает в Docker

Не используйте `127.0.0.1:3100` из Caddy-контейнера: loopback там указывает на сам контейнер. Создайте общую external-сеть, подключите к ней существующий Caddy, `frontend` и `api`, назначьте сетевые aliases и проксируйте на них. Сначала получите фактические имя и сети Caddy:

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
docker inspect ИМЯ_CADDY --format '{{json .NetworkSettings.Networks}}'
```

Имена контейнеров и сетей нельзя угадывать; используйте значения с VPS.
