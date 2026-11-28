# naive_sing_box

Панель управления [NaïveProxy](https://github.com/klzgrad/naiveproxy) с учётом
трафика, лимитами, сроками подписок, выборочным роутингом через Cloudflare WARP и
бэкапом базы для быстрого переезда.

Сервером naive выступает **Caddy с плагином `forward_proxy`** (форк klzgrad) —
каноничный способ поднять NaiveProxy: один порт 443, маскировка под обычный сайт
для не-прокси трафика. Клиентам выдаётся sing-box-профиль через подписку
(sing-box app, Hiddify, Karing).

## Возможности

- **Клиенты**: добавление/удаление/редактирование, учёт трафика (точный, по
  байтам), лимит трафика, срок действия периода с опциональным автопродлением
  (месячный сброс квоты). Клиент автоматически отключается при исчерпании лимита
  или истечении срока.
- **Подписка** отдаёт клиенту остаток трафика и дату окончания (заголовок
  `Subscription-Userinfo`; на веб-странице подписки — полоса остатка + дата).
- **Cloudflare WARP-роутинг**: заданные в панели домены (напр. Gemini) идут через
  WARP, остальное — напрямую. С авто-fallback на direct при недоступности роутера.
- **Бэкап/переезд**: экспорт/импорт всей БД через панель (`pg_dump`/`pg_restore`).
- **Панель** на Vue 3 + shadcn-vue.

## Архитектура

```
                         Интернет
                            │ :443 (TLS, ACME)
              ┌─────────────▼──────────────┐
              │  caddy + forward_proxy      │  naive-сервер (вендоренный
              │  (patched: учёт байт в лог) │  форк forwardproxy)
              └──┬──────────┬─────────┬─────┘
  CONNECT+auth   │ /api,/sub │ /admin  │ прочее → заглушка (SkyDrive)
  (naive-прокси) │           │         │
        │        ▼           ▼         │
        │   ┌──────────┐  ┌──────────┐ │
        │   │ fastapi  │  │ frontend │ │  (nginx, /admin)
        │   │          │──┼─ postgres│ │
        │   └────┬─────┘  └──────────┘ │
        │        │ читает traffic-лог, пишет warp-domains.txt
        │        │ hot-reload Caddy через Admin API (:2019)
        ▼        ▼
   upstream   warp-router (sing-box egress-сайдкар)
   socks5 ──► ├─ домен ∈ WARP-списке → WireGuard(WARP) → Cloudflare
   (если      └─ иначе                → direct         → IP сервера
    роутер
    здоров)
```

**Сервисы (docker-compose):**

- **caddy** — naive-сервер на 443 (вендоренный форк `caddy/forwardproxy`,
  пропатчен: пишет per-tunnel байты и username в JSON-лог). Маршрутизирует
  `/api`,`/sub` → fastapi, `/admin` → frontend, остальное → заглушка.
- **fastapi** — REST API + панель-бэкенд. Тейлит traffic-лог и агрегирует трафик
  per-client; фоновый maintenance-loop сбрасывает периоды и enforce'ит лимиты;
  hot-reload Caddy через **Admin API** (без `docker.sock`, без разрыва соединений).
- **frontend** — Vue 3 + shadcn-vue, под `/admin/`.
- **postgres** — админы, клиенты, настройки, WARP-домены.
- **warp-router** — sing-box egress-сайдкар. Сам регистрирует WARP через `wgcf`,
  роутит домены из `warp-domains.txt` через WireGuard-WARP, остальное — direct.
  Следит за файлом и перезапускается при изменении списка.

## Как это работает

**Учёт трафика.** Форк `forwardproxy` при закрытии туннеля пишет
`{"user","up","down"}` в `/var/log/caddy/traffic.log` (общий volume). FastAPI
тейлит лог и инкрементит `used_bytes` клиента. Enforcement и месячный сброс —
периодическим джобом; при изменении набора активных клиентов Caddyfile
перегенерируется и применяется через Admin API.

**WARP.** Пока `warp-router` здоров, Caddy гонит весь прокси-трафик в него
(`upstream socks5://warp-router:1080`); sing-box разводит по домену WARP/direct.
Правка списка доменов в панели трогает только роутер (Caddy не релоадится). Если
роутер упал — maintenance-loop убирает `upstream`, трафик идёт напрямую, при
восстановлении — возвращает.

## Требования

- Сервер с публичным IP, Docker + Docker Compose.
- Домен с A-записью на IP сервера (нужен для ACME).
- Открытые порты **80** и **443**.

## Развёртывание

```bash
git clone https://github.com/ArtemDan1/naive_sing_box.git
cd naive_sing_box
cp .env.example .env      # отредактируйте (обязательно смените JWT_SECRET и ADMIN_PASSWORD)
docker compose up -d --build
```

| Переменная          | Описание                                                        |
|---------------------|-----------------------------------------------------------------|
| `DATABASE_URL`      | строка подключения к Postgres                                   |
| `JWT_SECRET`        | длинная случайная строка (`openssl rand -hex 32`)               |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | учётка администратора панели (применяется на каждом старте и после импорта БД) |
| `DOMAIN`            | домен, напр. `vpn.example.com` (нужен для сертификата; задаётся **только в env**, из панели убран) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | параметры БД                  |

На первом старте применяются миграции, создаётся админ и запись настроек,
генерируется Caddyfile; Caddy получает TLS-сертификат для домена.

## Использование

1. Откройте `https://<DOMAIN>/admin/`, войдите под `ADMIN_USERNAME`/`ADMIN_PASSWORD`.
2. **Клиенты**: добавьте клиента (имя, лимит трафика в ГБ, период в днях,
   автопродление). Скопируйте ссылку подписки / кнопки sing-box · Hiddify · QR.
3. **WARP**: впишите домены (по одному на строку) для прогона через Cloudflare WARP.
4. **Бэкап**: скачайте `.dump` для переезда; на новом сервере загрузите его
   (перезаписывает БД).

## Подписка

`GET https://<DOMAIN>/sub/<sub_uuid>` возвращает sing-box-профиль (формат
подбирается по `User-Agent`: Hiddify — только `outbounds`, остальные — полный
профиль) с заголовками `profile-title`, `profile-update-interval` и
`Subscription-Userinfo` (upload/download/total/expire — клиент показывает остаток
и срок). Браузер получает красивую страницу с QR, дип-линками и остатком/сроком.

> **Ограничения клиентов.** naive-outbound в sing-box работает поверх `libcronet`;
> многие мобильные сборки её не содержат. Проверенный мобильный клиент — **Karing**.

## Локальная разработка

### Backend
```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest                            # тесты
uvicorn app.main:app --reload     # нужен доступный Postgres из DATABASE_URL
```

### Frontend
```bash
cd frontend
npm install
npm run dev        # dev-сервер, проксирует /api на localhost:8000
npm test           # vitest (хелперы + api-слой)
npm run build      # прод-сборка (admin + страница подписки)
```

## Эксплуатационные заметки

- Учёт трафика фиксируется **в момент закрытия туннеля** — долгие туннели
  обновляют счётчик с задержкой (приемлемо для MVP).
- Правка WARP-списка перезапускает sing-box в сайдкаре (суб-секундный обрыв через
  роутер, подстрахован авто-fallback'ом).
- Импорт БД перезаписывает данные (клиенты, WARP-домены); выполняется с
  подтверждением. Домен и учётка админа **всегда берутся из `.env`** — из дампа
  они не восстанавливаются. После восстановления автоматически применяются
  миграции, так что дамп со старой версии поднимается до текущей схемы.
- Caddy hot-reload идёт через Admin API (`:2019`, только внутренняя сеть); наружу
  смотрит только 443/80.

## Документация

Дизайны и планы — в `docs/superpowers/specs/` и `docs/superpowers/plans/`.
