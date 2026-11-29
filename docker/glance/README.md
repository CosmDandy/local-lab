# Glance

Локальный дашборд: <http://localhost:8082>, страницы **Home** и **Infrastructure**.
Образ закреплён: `glanceapp/glance:v0.8.7`. Homepage не изменяется.
Все прежние ссылки, параметры URL и RSS сохранены.

## Запуск и остановка

Из `docker/glance`:

```sh
sops exec-env ../homepage/secrets.sops.yaml 'docker compose config --quiet'
sops exec-env ../homepage/secrets.sops.yaml 'docker compose up -d'
docker logs --tail 50 local-glance-glance-1
sops exec-env ../homepage/secrets.sops.yaml 'docker compose down'
```

`config --quiet` — обязательная проверка перед запуском; обычный `config`,
`config:print` и `docker inspect` могут вывести секреты, не используйте их для отчётов.
Проект `local-glance` публикует только `127.0.0.1:8082`.
Конфигурация и assets монтируются read-only. Docker socket не используется.

SOPS передаёт три существующих Proxmox-токена через окружение Compose в Glance.
Зашифрованный источник `../homepage/secrets.sops.yaml` сохраняется без изменений;
расшифрованные файлы не создаются, секреты не попадают в шаблоны браузера.
Токены используются только в серверных HTTP-заголовках, запросы — исключительно GET.
Окружение контейнера доступно владельцу Docker: это не изоляция от администратора.
После смены токенов повторите запуск с `--force-recreate` после `up -d`.

Откат запуска — `down` выше: удаляется только локальный проект Glance.
Для отката виджетов уберите include `proxmox.yml` / `gatus.yml`, добавленные
Server Stats / HTML-карточки и три переменные окружения из `compose.yaml`;
исходные ссылки и RSS не требуют восстановления. Удалять Homepage не нужно.

## Реальные данные и ограничения

- **Proxmox:** Custom API `/api2/json/cluster/resources`, CPU, RAM (% и GiB),
  запущенные/видимые QEMU VM по узлам, отдельное число LXC. Один запрос для KVT
  показывает все три узла; Local 02 использует отдельный токен и запрос.
  Счётчики ограничены видимостью существующих API-токенов, это не аудит ACL.
  Самоподписанные сертификаты разрешены только для частных Proxmox/BMC адресов.
- **Local 01:** API настроен, но `10.0.1.101` недоступен: macOS возвращает
  `No route to host`, запрос из Glance/Docker завершается timeout. Остаётся явная
  ошибка, а не нули; при восстановлении маршрута карточка обновится автоматически.
- **Публичный Gatus:** `/api/v1/endpoints/statuses` возвращает настоящие проверки;
  последние результаты сортируются по времени, показаны UP/DOWN, задержка и возраст.
  Процент — доля успешных **сохранённых** проверок, не SLA за сутки/месяц.
  Пустая история обозначается NO DATA/N/A. Данные не являются VPN-трафиком.
- **Закрытый Gatus / Remnawave:** проверенные GET API вернули HTTP 401.
  Доступных настроенных read-only токенов нет; приватные метрики не добавлены.
  Headscale/VictoriaMetrics/Grafana API не обходятся и дополнительные секреты не ищутся.
- **Мониторы:** сохранены группы Lab Services, Provider Status, Hypervisors,
  Cloud Lab, Monitoring и Hardware Management. Public Status проверяет JSON API,
  остальные HTTP-проверки — доступность страницы, не здоровье backend API.
  Успешная страница входа не доказывает работоспособность приложения.
  Ошибки сети/авторизации не означают, что сервис выключен.
- **Grafana iframe:** запрос `d-solo/remnawave-health?orgId=1&panelId=1`
  перенаправляется на `/login`, ответ содержит `X-Frame-Options: DENY`.
  Chromium также подтвердил `Refused to display ... X-Frame-Options ... deny`
  в изолированной браузерной проверке с временным iframe (он не сохранён в конфигурации).
  Поэтому вместо неработающего iframe показана явная карточка со ссылкой;
  обе исходные ссылки VPN/Nodes сохранены. Anonymous access, CSP и настройки
  Grafana не менялись; ID панели не считается проверенным рабочим panel ID.
- **Server Stats:** настоящий встроенный `server-stats`, `type: local`.
  CPU/RAM/uptime относятся к Linux `/proc` контейнера в **OrbStack VM**, а не
  к физическому macOS-хосту и не гарантируют cgroup-scoped показатели контейнера.
  Disk в этом окружении возвращает `n/a`; mountpoints скрыты, цифры не подменяются.
  Удалённые stats требуют [Glance Agent](https://github.com/glanceapp/agent);
  агенты нигде не устанавливались, remote-сервисы не перезапускались.
- IMM/iLO открывают прежние локальные bridge URL в браузере, а проверяются
  исходные hardware-адреса из Docker. Weather — Kaluga через Open-Meteo,
  часы — локальное время браузера плюс Europe/Moscow.

## Community templates и совместимость

Проверенные исходники community-widgets на revision
`500f66425d0b2564af0c30190d113e6af48b47c6`:

- [Gatus, Jack-Overflow](https://github.com/glanceapp/community-widgets/blob/500f66425d0b2564af0c30190d113e6af48b47c6/widgets/gatus/README.md)
  → `config/gatus.yml`: переиспользованы агрегирование результатов и layout,
  добавлены проверки пустой истории/HTTP, сортировка timestamps и честная подпись окна.
- [Proxmox VE Nodes, ralphocdol](https://github.com/glanceapp/community-widgets/blob/500f66425d0b2564af0c30190d113e6af48b47c6/widgets/proxmox-ve-nodes/README.md)
  → `config/proxmox.yml`: адаптированы обход узлов и CPU/RAM расчёты под cluster
  resources; disk заменён полезным числом VM, добавлены проверки доступности полей.

Только локальные YAML/Go HTML templates, без extension-сервера, внешнего JS,
действий управления или credentials в HTML. Для v0.8.7 проверены
[Custom API](https://github.com/glanceapp/glance/blob/v0.8.7/docs/custom-api.md) и
[Server Stats / iframe / env](https://github.com/glanceapp/glance/blob/v0.8.7/docs/configuration.md).

## Проверка

Проверены реальные API и отрисовка обеих страниц Chromium/Playwright при ширинах
360/390/414/768/1280/1920. Горизонтального overflow и JS/console errors нет.
На мобильных Glance показывает колонки по переключателю в нижней панели;
Server Stats и fallback находятся в правой колонке. Скриншоты не содержат токенов.
Значения действующих токенов дополнительно проверены на отсутствие в HTML,
логах Glance и файлах `docker/glance`, без их вывода.
Ошибки недоступных API/мониторов остаются видимыми и не маскируются.
