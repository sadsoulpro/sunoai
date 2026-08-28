# SunoStreamer MVP

Self-hosted панель для постановки музыкальных генераций в очередь, управления артистами и хранения оригинальных WAV. Панель не использует Suno API: отдельный worker управляет обычным сайтом через Playwright и постоянный профиль Chromium.

## Что уже работает

- защищённый вход одного владельца;
- любое количество артистов с собственными prompt, BPM, instrumental-режимом и папкой;
- последовательная очередь в Redis, которая работает независимо от открытой вкладки;
- состояния `queued`, `generating`, `downloading`, `downloaded`, `error`, `manual_action`;
- persistent Chromium profile, ручной вход через noVNC и остановка при CAPTCHA/MFA/Cloudflare;
- скриншот страницы при ошибке;
- проверка RIFF/WAVE перед сохранением, нумерация и раздельные папки артистов;
- WAV-плеер, скачивание и удаление в панели;
- mock-режим, который проверяет весь конвейер без расхода кредитов Suno;
- Docker Compose с Next.js, FastAPI, PostgreSQL, Redis, worker и опциональным Caddy/HTTPS;
- пакетная обработка Suno: один запуск создаёт две версии, обе скачиваются как WAV.

Три стартовых проекта добавляются только при первом запуске пустой базы. После этого это обычные записи PostgreSQL: их можно менять, удалять и добавлять новые.

## Развёртывание на VPS

Для `sunoai.space` рядом с уже работающим сайтом используйте отдельную пошаговую инструкцию: [DEPLOY.md](DEPLOY.md). Она подключает приложение к существующему Caddy без конфликта за порты `80/443`.

Требования: Ubuntu/Debian VPS с Docker Compose, 4 ГБ RAM (лучше 8 ГБ), 2 CPU, свободные порты 80/443 и A/AAAA-запись домена на VPS.

```bash
cp .env.example .env
openssl rand -hex 32
```

В `.env` обязательно задайте реальный `DOMAIN`, `ADMIN_EMAIL`, длинный `ADMIN_PASSWORD`, отдельный `POSTGRES_PASSWORD` и результат команды выше как `JWT_SECRET`. Для первого безопасного прогона оставьте:

```dotenv
SUNO_AUTOMATION_MODE=mock
COOKIE_SECURE=true
```

Запуск:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f api worker caddy
```

После запуска откройте `https://ваш-домен` и войдите значениями `ADMIN_EMAIL` / `ADMIN_PASSWORD`. Нажмите «Сгенерировать» для одного запуска: через несколько секунд в медиатеке появятся два тестовых WAV. Это проверяет панель, БД, Redis, worker, volume и раздачу аудио.

## Первый вход в Suno

noVNC намеренно опубликован только на loopback VPS и не доступен из интернета. На своём компьютере создайте SSH-туннель:

```bash
ssh -L 7900:127.0.0.1:7900 user@your-vps
```

Для аккаунта Google сначала включите режим обычного Chrome:

```dotenv
BROWSER_LOGIN_ONLY=true
```

Пересоздайте worker и откройте `http://localhost:7900/vnc.html?autoconnect=true&resize=scale`. Внутри noVNC запустится официальный Google Chrome без управления Playwright. Войдите в Suno вручную, а затем полностью закройте окно Chrome. Worker сохранит маркер успешного ручного входа и автоматически запустит Playwright с тем же профилем. Cookies и localStorage останутся в Docker volume `/data/chromium-profile`; пароль Google/Suno приложение не получает и не хранит.

После успешного входа можно вернуть `BROWSER_LOGIN_ONLY=false`: сохранённая сессия останется рабочей при последующих перезапусках.

Затем поменяйте в `.env`:

```dotenv
SUNO_AUTOMATION_MODE=real
```

и пересоздайте worker:

```bash
docker compose up -d --force-recreate worker
docker compose logs -f worker
```

В real-режиме Chromium открывается на `/create` при старте worker. Если Suno показывает CAPTCHA, проверку Google, MFA или повторный вход, задача получает статус «Нужно действие». Worker не пытается обходить защиту.

## Калибровка реального интерфейса

Suno регулярно меняет разметку. Все UI-селекторы находятся в одном файле: `worker/app/selectors.py`, а сценарий — в `worker/app/suno.py`. Первый реальный прогон следует делать с одним треком и открытым noVNC. Если элемент не найден, панель сохранит скриншот в `/data/screenshots/` и покажет ссылку рядом с ошибкой.

Сценарий скачивает только пункт WAV из меню Suno и затем проверяет сигнатуру файла. MP3 не конвертируется. Перед эксплуатацией убедитесь, что ваш тариф и условия Suno разрешают необходимый способ использования и объём автоматизации.

## Данные и обслуживание

Внутри volume `app_data` используются:

```text
/data/artists/<slug>/001-title.wav
/data/chromium-profile/
/data/downloads/
/data/screenshots/
```

Обновление и просмотр состояния:

```bash
docker compose pull
docker compose up -d --build
docker compose ps
docker compose logs --tail=200 worker
```

Для резервной копии нужны два независимых объекта: dump PostgreSQL и Docker volume `app_data`. Не запускайте одновременно два worker с одним Chromium profile.

## Границы текущего MVP

Mock-конвейер и реальный запуск подтверждены end-to-end. Текущий сценарий открывает `Advanced`, задаёт `[instrumental]` в `Lyrics`, заполняет `Styles`, получает две версии за один запуск и скачивает обе через `WAV Audio → Download File`. Suno регулярно меняет интерфейс, поэтому первый прогон после обновлений всё равно следует выполнять под наблюдением через noVNC.
