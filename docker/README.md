# Homepage Stack

Один Compose-проект `homepage-stack`, три самостоятельных блока через `include`:

| Каталог | Сервисы | Назначение |
|---|---|---|
| `homepage/` | `homepage` | Панель и её конфигурация |
| `ilo-bridge/` | `ilo-bridge`, `ilo-transport` | Локальный nginx с кешем и изолированный транспорт старого TLS |
| `imm-bridge/` | `imm-bridge` | Локальный nginx с кешем и исправлениями HTTP для IBM IMM |

У каждого блока своя сеть. Homepage не зависит от доступности BMC;
`ilo-transport` не публикует порты на хосте. Внешние адреса остаются прежними:
Homepage — `http://localhost:3000/`, iLO — `http://127.0.0.1:8443/`,
IMM — `http://localhost:8070/`. Оба BMC-входа доступны только через loopback.
Ссылки на `localhost` работают в браузере на машине, где запущен стек.

## Управление

Нужен Docker Compose с поддержкой `include` и `post_start` (v2.30+).
Секреты Homepage остаются в `homepage/secrets.sops.yaml`; расшифрованные файлы не создаются.
Все команды ниже выполняются из `docker/`:

```sh
sops exec-env homepage/secrets.sops.yaml 'docker compose config --quiet'
sops exec-env homepage/secrets.sops.yaml 'docker compose --dry-run up -d --build'
sops exec-env homepage/secrets.sops.yaml 'docker compose up -d --build'
sops exec-env homepage/secrets.sops.yaml 'docker compose ps'
sops exec-env homepage/secrets.sops.yaml 'docker compose logs --tail 50 ilo-bridge ilo-transport'
```

Блоки обслуживаются отдельно в том же проекте:

```sh
sops exec-env homepage/secrets.sops.yaml 'docker compose up -d --build ilo-bridge ilo-transport'
sops exec-env homepage/secrets.sops.yaml 'docker compose up -d imm-bridge'
sops exec-env homepage/secrets.sops.yaml 'docker compose up -d homepage'
sops exec-env homepage/secrets.sops.yaml 'docker compose down'
```

Не запускайте одновременно отдельные проекты из вложенных каталогов:
фиксированные имена контейнеров и порты будут конфликтовать. Для остановки всего
стека не нужен `down -v`: обычный `down` сохраняет кеш.

При создании контейнера Homepage hook `post_start` дожидается HTTP-сервера и один
раз вызывает штатный `/api/revalidate`. Без этого образ v2.0.0 показывает встроенную
демо-панель вместо смонтированной конфигурации до ручного нажатия Refresh.

## Кеш BMC

Два независимых named volume: `homepage-stack_ilo-cache` и
`homepage-stack_imm-cache`. Каждый ограничен 64 МиБ, срок свежести по умолчанию — 24 часа;
неиспользуемые файлы удаляются через 7 дней. Первый запрос прогревает кеш,
следующие получают локальную копию. Кеш не заменяет доступность контроллера.

- **iLO:** только 13 файлов, проверенных на публичной странице входа. Для них
  игнорируется query string: прошивка добавляет меняющийся `_=timestamp` даже
  к неизменному файлу локализации. Из cookies разрешён только навигационный
  `sessionUrl`; любые другие cookies и Authorization обходят кеш.
- **IMM:** только расширения статики с соответствующим Content-Type. Любые
  cookies, Authorization или query string обходят кеш. Реальный IMM выключен
  при настройке: корректность политики проверяется на тестовом upstream,
  а выигрыш и работу после авторизации нужно проверить после включения сервера.
- HTML, API, сессии, ошибки и POST не кешируются. `Set-Cookie`, `private` и
  `no-store` от upstream не игнорируются. Динамические ответы идут без буферизации;
  буферизация включена только в маршрутах статики.
- Заголовок `X-BMC-Cache` на статике показывает `MISS`, `HIT` или `BYPASS`.

Контрольный замер iLO на рабочей станции, без искусственного замедления сети/CPU,
каждый запуск — в новом контексте Chromium с пустым браузерным кешем:

| Страница входа iLO | Время | Запуски |
|---|---:|---:|
| До кеширования | 8,46 с | Медиана 3 |
| Первый запрос с пустым кешем nginx | 9,36 с | 1 |
| С прогретым кешем nginx | 1,05 с | Медиана 3 |

Это замер страницы входа: действия после авторизации и удалённая консоль не проверены.

После обновления прошивки очистите соответствующий кеш, чтобы не смешать версии UI:

```sh
sops exec-env homepage/secrets.sops.yaml 'docker compose exec -T ilo-bridge find /var/cache/nginx/bmc -type f -delete'
sops exec-env homepage/secrets.sops.yaml 'docker compose exec -T imm-bridge find /var/cache/nginx/bmc -type f -delete'
```

Старый Alpine нужен только для TLS 1.0 / 3DES iLO 3. `socat` установлен при сборке
образа, а не скачивается при каждом запуске. Удалённые образы и пакеты этого EOL
дистрибутива могут со временем исчезнуть: сохраняйте собранный образ транспорта.

## Проверки

Из корня репозитория:

```sh
uv run docker/tests/test_stack.py
```

Тесты используют отдельные временные контейнеры, сети и volumes и удаляют только
свои ресурсы. Проверяются `include`, пути конфигурации, изоляция сетей, loopback-порты,
кеш после пересоздания контейнера, обход авторизации/cookies/POST, запрет кеша
динамики и приватных ответов, Host и исправление cookies IMM. Реальные BMC не нужны.
Также проверяются редиректы IMM и отсутствие нового лимита 1 МиБ на загрузки прошивки iLO.

## Переход с трёх проектов

Сначала проверьте конфигурацию, dry-run, сборку транспорта и тесты. Старые
`homepage`, `ilo-bridge`, `imm-bridge` нужно остановить перед общим запуском:
новые контейнеры сохраняют эти имена и порты. Не удаляйте старые экземпляры до
проверки нового стека — остановленные контейнеры можно временно переименовать.
Откат до завершения проверки: остановить новый проект без `-v`, вернуть старым
контейнерам имена и запустить их; при необходимости вернуть предыдущий nginx.conf IMM.
После успешной проверки старые контейнеры и их неиспользуемые сети можно удалить.
