# Task Tracker

Backend на FastAPI с подключением к PostgreSQL через SQLAlchemy и psycopg2. Приложение использует схему `task_tracker` из предыдущего задания.

## Интеграция с Frontend

Отдельный React-проект расположен рядом с бэкендом: `../task_tracker_frontend`.

Административные маршруты пользователей позволяют менять глобальную роль, активность и пароль. Создание требует `login`, `display_name` и `password` (8–128 символов). При редактировании можно опустить пароль, чтобы сохранить текущий хеш. Пароли хранятся в виде bcrypt-хешей. При успешном входе ранее сохранённый PBKDF2-хеш обновляется. Администратор может менять роль и активность других аккаунтов. Бизнес-связи с проектами и задачами препятствуют удалению пользователя (409).

`GET /projects/{id}/members` возвращает действующих участников доступного проекта с ролями, ID, именем и логином. Фронтенд использует этот маршрут для выбора исполнителя и доступных переходов статуса. Этот маршрут не меняет состав участников.

Списки поддерживают включительные числовые фильтры `user_id_min/max` для пользователей, `task_count_min/max` для проектов и `task_id_min/max` для задач. У задач также есть `due_from` и `due_to` с датой, временем и часовым поясом. Фильтры сочетаются с поиском, статусом и другими условиями и применяются до расчёта пагинации.

Для демонстрации UI без изменения рабочей базы запустите `.\.venv\Scripts\python.exe scripts/demo_server.py`. Нужен работающий PostgreSQL и право CREATEDB у роли из `.env`, как для тестов. Скрипт создаёт новую временную базу, загружает схему и seed, запускает API на `127.0.0.1:8002`. При штатной остановке Ctrl+C удаляется только созданная им демонстрационная база. Подробный сценарий защиты — `../task_tracker_frontend/DEMO.md`.

```text
app/
├── __init__.py
├── main.py
├── config.py
├── database.py
├── dependencies.py
├── models/
│   ├── __init__.py
│   ├── auth_session.py
│   ├── enums.py
│   ├── project.py
│   ├── project_member.py
│   ├── task.py
│   ├── task_change.py
│   ├── task_comment.py
│   └── user.py
├── schemas/
│   ├── __init__.py
│   ├── common.py
│   ├── pagination.py
│   ├── project.py
│   ├── task.py
│   └── user.py
├── routers/
│   ├── __init__.py
│   ├── projects.py
│   ├── tasks.py
│   └── users.py
└── services/
    ├── __init__.py
    ├── crud.py
    ├── pagination.py
    └── user_service.py
.env
.env.example
requirements.txt
01_schema.sql
02_seed.sql
postman/
└── Task Tracker CRUD.postman_collection.json
README.md
```

## Запуск в Windows

Команды выполняются в PowerShell из корня проекта. Для нового экземпляра проекта создайте окружение командой `py -3.12 -m venv .venv`.

```powershell
. .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Если PowerShell блокирует активацию, используйте `.\.venv\Scripts\python.exe` вместо `python` в командах ниже.

### С подготовленной локальной базой

В этом рабочем каталоге база разработки `task_tracker_dev` хранится в `.postgres-data`. В `.env` уже указан адрес подключения. Из корня проекта запустите приложение и при необходимости PostgreSQL одной командой.

```powershell
.\start-dev.ps1
```

Если запускаете `app\main.py` кнопкой Run в PyCharm, сначала включите PostgreSQL из PowerShell.

```powershell
$pg = 'C:\Program Files\PostgreSQL\17\bin'
$data = Join-Path (Get-Location) '.postgres-data'
$log = Join-Path (Get-Location) '.postgres.log'
& "$pg\pg_ctl.exe" -D $data -l $log -o '-h 127.0.0.1 -p 55439' -w start
```

Чтобы остановить локальную базу после работы, выполните `& "$pg\pg_ctl.exe" -D $data -m fast -w stop`.

### С другой базой PostgreSQL

При первом запуске создайте отдельную пустую базу и выполните `01_schema.sql`, затем `02_seed.sql` для тестовых данных. Команды ниже предполагают, что PostgreSQL запущен на порту 5432, а `createdb` и `psql` доступны через `PATH`.

```powershell
$env:PGCLIENTENCODING = 'UTF8'
createdb -h 127.0.0.1 -U postgres -T template0 -E UTF8 --locale-provider=icu --icu-locale=ru task_tracker_dev
psql -X -h 127.0.0.1 -U postgres -d task_tracker_dev -v ON_ERROR_STOP=1 -f 01_schema.sql -f 02_seed.sql -f migrations/001_search_indexes.up.sql -f migrations/002_report_indexes.up.sql -f migrations/003_user_roles.up.sql
```

Создайте `.env` по образцу `.env.example` и укажите фактические имя пользователя, пароль, хост, порт и имя базы. Специальные символы в пароле кодируйте для URL. Затем выполните `python -m app.main`. [Документация SQLAlchemy по строкам подключения](https://docs.sqlalchemy.org/en/20/core/engines.html#database-urls).

## Аутентификация и роли

Задайте в локальном `.env` случайный `JWT_SECRET_KEY` длиной от 32 байт. Ключ можно сгенерировать командой `python -c "import secrets; print(secrets.token_urlsafe(48))"`. `ACCESS_TOKEN_EXPIRE_MINUTES` задаёт срок жизни JWT от 1 до 60 минут, по умолчанию 30. На существующей базе перед запуском выполните `migrations/003_user_roles.up.sql`. Миграция сохраняет права администраторов и даёт глобальную роль менеджера действующим руководителям проектов.

| Маршрут | Доступ |
| --- | --- |
| `POST /auth/register` | Публичный. Поля `login`, `display_name`, `password`. Аккаунт получает роль `user`. |
| `POST /auth/login` | Публичный. Принимает `login` и `password`, возвращает JWT и срок жизни. |
| `GET /auth/me`, `POST /auth/logout` | Действующий Bearer JWT. Выход отзывает текущий сеанс. |
| `/tasks/`, `/projects/`, PDF задачи | Действующий JWT и доступ к соответствующему проекту. Изменения задач проверяются по назначению и проектной роли. |
| `/stats/*`, дашборд, аналитика и топ проектов | `manager` и `admin`. Менеджер видит только доступные ему проекты. |
| `GET /admin/users`, CRUD пользователей, изменение проектов | `admin`. |

JWT содержит идентификатор пользователя и стандартные служебные поля. API проверяет подпись, срок жизни, наличие сеанса, активность аккаунта и его текущую роль. В задачах `assignee_id` указывает исполнителя, а автора действия API получает из JWT. Отсутствующий, просроченный или отозванный JWT даёт 401, недостаточная роль — 403. Смена пароля и блокировка аккаунта отзывают его сеансы.

Для Swagger выполните `POST /auth/login`, скопируйте `access_token` и введите его через **Authorize**. Для демонстрации используйте `scripts/demo_server.py` с временной базой на порту 8002. Учебные аккаунты `admin`, `olga`, `anna`, `ivan` используют пароль `TaskTrackerDemo2026!`. Сценарий регистрации, входа, 401, 403 и выхода собран в [коллекции Postman](postman/Task%20Tracker%20Auth.postman_collection.json).

## Отчёты по задачам

В React-приложении откройте «Отчёты». Дашборд показывает четыре KPI по задачам со сроком в периоде: всего, выполнено, в работе (статус `in_progress`) и просрочено (открытые задачи с истёкшим сроком). Линейный график показывает количество задач по дням срока. При переключении периода дашборд повторно использует данные из памяти страницы до 60 секунд в рамках текущего сеанса. Во вкладке «По приоритетам» выберите даты вручную или примените быстрый фильтр за 30 или 365 дней, затем скачайте CSV или Excel. Кнопка «Скачать карточку (PDF)» находится в карточке существующей задачи.

| GET | Результат |
| --- | --- |
| `/reports/dashboard/kpi?period=month` | Четыре показателя и границы периода |
| `/reports/dashboard/deadlines-chart?period=week` | Всего, выполнено и просрочено по дням, включая дни без задач |
| `/reports/top-projects?limit=10` | Топ доступных проектов по числу задач за всё время |
| `/reports/analytics/tasks-by-priority` | Итоги SQL `GROUP BY` по приоритетам, JSON |
| `/reports/analytics/tasks-by-priority/csv` | CSV с разделителем `;` и UTF-8 BOM |
| `/reports/analytics/tasks-by-priority/excel` | XLSX с числовыми ячейками |
| `/reports/documents/task/{task_id}/pdf` | Печатная карточка задачи |

Для трёх вариантов аналитики передавайте `date_from` и `date_to` в формате `YYYY-MM-DD`. Обе даты включены, границы вычисляются в UTC. Периоды `week`, `month` и `year` охватывают 7, 30 и 365 календарных дней до сегодняшнего дня включительно. Администратор видит все проекты, менеджер — проекты с действующим членством. PDF чужой или отсутствующей задачи возвращает 404.

Для демонстрации запустите `.\.venv\Scripts\python.exe scripts/demo_server.py`, откройте [Swagger UI](http://127.0.0.1:8002/docs) и авторизуйтесь с JWT аккаунта `admin`. CSV и Excel проверяйте на одном наборе дат, PDF — например, на задачах 1 и 4. Те же запросы доступны в [коллекции Postman](postman/Task%20Tracker%20Reports.postman_collection.json). Для React используйте `API_PROXY_TARGET=http://127.0.0.1:8002` при запуске Vite. На Linux для PDF установите DejaVu Sans или укажите путь к TTF с кириллицей в `REPORTS_PDF_FONT`. В Windows автоматически используется Arial.

На существующей базе примените `migrations/002_report_indexes.up.sql`. Индекс по сроку включает приоритет и статус для глобальных отчётов. Для участника PostgreSQL также может использовать имеющийся индекс по проекту и сроку. После загрузки репрезентативных данных выполните `ANALYZE task_tracker.tasks`, затем запустите `scripts/explain_reports.sql` через `psql -f`. На небольшом наборе данных PostgreSQL может предпочесть последовательное сканирование.

На временной базе PostgreSQL 17 со 100 000 синтетических задач за четыре года недельный запрос выбрал 487 строк. В этом замере `Execution Time` составило 2,988 мс без нового индекса и 0,135 мс с `Index Only Scan` по `tasks_report_due_idx`.

При заданном `REPORTS_REDIS_URL` глобальный отчёт администратора кэшируется на 60 секунд. JSON, CSV и Excel используют один агрегат. При недоступном Redis запрос выполняется в PostgreSQL. Для участников запрос сразу учитывает актуальное членство. CSV отдаётся генератором, XLSX формируется во временный файл и отдаётся порциями. В Python поступает только результат агрегации по трём приоритетам.

### К следующему занятию

- **JWT.** Прочитайте про claims `sub`, `exp`, `iss` и `aud`. Для подписанного JWT проверьте подпись, разрешённый алгоритм, время действия, издателя и получателя. В payload не храните секреты. [RFC 7519](https://www.rfc-editor.org/rfc/rfc7519.html), [рекомендации RFC 8725](https://www.rfc-editor.org/rfc/rfc8725.html).
- **OAuth 2.0.** Для браузерного клиента рассмотрите Authorization Code с PKCE (`S256`). Клиент отправляет `code_challenge` при перенаправлении на сервер авторизации и предъявляет `code_verifier` при обмене кода на токен. Для входа через внешний провайдер рассмотрите OpenID Connect поверх OAuth 2.0. [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html), [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html).
- **Роли Task Tracker.** Администратор управляет пользователями и читает глобальные отчёты. Руководитель редактирует и принимает задачи своего проекта. Исполнитель переводит назначенные ему задачи по разрешённым статусам. Наблюдатель читает данные проекта. API проверяет текущее членство в проекте для каждого запроса к его данным.

## Задание 2 Создание таблиц из ORM

Модели в `app/models` описывают все семь сущностей ER-диаграммы ПЗ 2. В `ProjectMember` ключ состоит из `project_id` и `user_id`. Исполнитель задачи связан с участием в том же проекте через составной внешний ключ `(project_id, assignee_id)`. Связи `Task.assignee_membership` и `ProjectMember.assigned_tasks` используются для чтения. Чтобы назначить исполнителя, запишите его идентификатор в `Task.assignee_id`.

Для демонстрации создайте пустую базу PostgreSQL `task_tracker_orm`. Укажите её `DATABASE_URL` в переменных запуска или в отдельной конфигурации PyCharm. Роли подключения нужно право на создание схемы в этой базе. В PowerShell с активным `.venv` запустите:

```powershell
$env:CREATE_TABLES = '1'
python -m app.main
```

FastAPI импортирует семь моделей в `app/main.py` и при старте создаёт схему `task_tracker` и её таблицы через `Base.metadata.create_all()`. Для обычной работы используйте базу, подготовленную скриптами `01_schema.sql` и `02_seed.sql`. Первый скрипт также устанавливает индексы, представление просрочки и триггеры бизнес-правил. [Документация SQLAlchemy по `create_all()`](https://docs.sqlalchemy.org/en/20/core/metadata.html#sqlalchemy.schema.MetaData.create_all).

Скриншоты DBeaver из проверочной базы:

- [Диаграмма семи таблиц и связей](screenshots/04-dbeaver-schema-diagram.jpg)
- [Столбцы и типы данных tasks](screenshots/01-dbeaver-tasks-columns.jpg)
- [Внешние ключи tasks](screenshots/02-dbeaver-tasks-foreign-keys.jpg)
- [Составной первичный ключ project_members](screenshots/03-dbeaver-project-members-primary-key.jpg)

## Проверка

В локальном `.env` задано `APP_PORT=8001`. Параметр применяется при запуске через `start-dev.ps1` и при прямом запуске `app\main.py` из PyCharm. Если порт занят, укажите другой свободный порт в `.env` и перезапустите приложение. Если `APP_PORT` отсутствует, используется `8000`.

В другом окне PowerShell выполните команды, пока приложение запущено.

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
$loginBody = @{ login = 'olga'; password = 'TaskTrackerDemo2026!' } | ConvertTo-Json
$session = Invoke-RestMethod http://127.0.0.1:8001/auth/login -Method Post -ContentType 'application/json' -Body $loginBody
Invoke-RestMethod http://127.0.0.1:8001/auth/me -Headers @{ Authorization = "Bearer $($session.access_token)" }
```

`GET /health` возвращает `{"status":"ok","database":"ok"}`. Приложение проверяет доступ к таблице `task_tracker.users` при запуске и при каждом запросе к `/health`. [Документация FastAPI по lifespan](https://fastapi.tiangolo.com/advanced/events/).

`GET /auth/me` возвращает профиль Ольги Соколовой после входа в учебный аккаунт. Интерактивная документация доступна по адресу [Swagger UI](http://127.0.0.1:8001/docs).

## CRUD для проектов и задач

| Метод | Проекты | Задачи | Успешный ответ |
| --- | --- | --- | --- |
| POST | `/projects/` | `/tasks/` | `201` |
| GET | `/projects/` | `/tasks/` | `200`, объект с `items` и метаданными |
| GET | `/projects/{project_id}` | `/tasks/{task_id}` | `200`, одна запись |
| PUT | `/projects/{project_id}` | `/tasks/{task_id}` | `200`, полная замена редактируемых полей |
| PATCH | `/projects/{project_id}` | `/tasks/{task_id}` | `200`, обновление переданных полей |
| DELETE | `/projects/{project_id}` | `/tasks/{task_id}` | `204`, пустое тело |

Списки `/users/`, `/projects/` и `/tasks/` принимают `page` (от `1`, по умолчанию `1`), `per_page` (от `1` до `100`, по умолчанию `10`), `sort_by` и `sort_order` (`asc` или `desc`, по умолчанию `asc`). Старые `offset/limit` заменены этими параметрами. Неизвестные query-параметры возвращают `400`.

| Список | Разрешённые `sort_by` | По умолчанию |
| --- | --- | --- |
| `/users/` | `user_id`, `login`, `display_name`, `name`, `is_admin`, `role` | `user_id` |
| `/projects/` | `project_id`, `name`, `description` | `project_id` |
| `/tasks/` | `task_id`, `project_id`, `assignee_id`, `title`, `due_at`, `priority`, `status` | `task_id` |

`name` у пользователей — псевдоним `display_name`. Список пользователей доступен администратору и содержит только публичные поля профиля. `/users/me` по-прежнему доступен любому пользователю с действующим сеансом. При совпадении значений сортировки записи дополнительно упорядочиваются по ID по возрастанию. Приоритет и статус сортируются в порядке PostgreSQL ENUM: `low → medium → high` и `todo → in_progress → in_review → done`.

```powershell
$loginBody = @{ login = 'admin'; password = 'TaskTrackerDemo2026!' } | ConvertTo-Json
$session = Invoke-RestMethod http://127.0.0.1:8001/auth/login -Method Post -ContentType 'application/json' -Body $loginBody
Invoke-RestMethod 'http://127.0.0.1:8001/admin/users?page=2&per_page=5&sort_by=name&sort_order=desc' -Headers @{ Authorization = "Bearer $($session.access_token)" }
```

На свежих тестовых данных ответ содержит два пользователя в `items` и метаданные:

```json
{
  "items": [
    {"user_id": 3, "login": "anna", "display_name": "Анна Орлова", "is_admin": false, "role": "manager", "is_active": true},
    {"user_id": 1, "login": "admin", "display_name": "Алексей Волков", "is_admin": true, "role": "admin", "is_active": true}
  ],
  "total": 7,
  "page": 2,
  "per_page": 5,
  "total_pages": 2
}
```

Порядок строк зависит от collation базы PostgreSQL; состав `items` в примере иллюстративный. `total` считает только доступные пользователю записи до применения пагинации. Страница за пределами данных возвращает `items: []` с исходным `total`. Для пустого списка `total_pages: 0`.

## Валидация и единый формат ошибок

Исключения `NotFoundError`, `ConflictError`, `ValidationError`, `UnauthorizedError`, `ForbiddenError` и `ServiceUnavailableError` определены в `app/exceptions.py`. Глобальные обработчики в `app/error_handlers.py` преобразуют их, ошибки валидации FastAPI и ошибки маршрутизации в `ErrorResponse`:

```json
{
  "code": "validation_error",
  "message": "Invalid request data",
  "details": [
    {"loc": ["query", "per_page"], "msg": "Input should be less than or equal to 100", "type": "less_than_equal"}
  ]
}
```

`details` всегда является массивом; для ошибок без привязки к полям он пустой. Невалидные запросы возвращают `400` (`validation_error`), отсутствие сеанса — `401` (`unauthorized`), недостаточные права — `403` (`forbidden`), отсутствие записи — `404` (`not_found`), конфликт уникальности или удаления связанных записей — `409` (`conflict`). `/health` возвращает `503` (`service_unavailable`), когда база недоступна. Неожиданные ошибки возвращают `500` (`internal_error`) без внутренних данных; подробности записываются в журнал сервера. `401` сохраняет заголовок `WWW-Authenticate: Bearer`.

Схемы Pydantic проверяют положительные ID в диапазоне PostgreSQL `bigint`, непустой текст, отсутствие нулевого байта, приоритеты и статусы из заданных наборов, дату со смещением часового пояса, неизвестные поля. PATCH требует хотя бы одно поле и запрещает `null` для обязательных данных. `review_reason`, если задана, должна быть непустой и передаваться со статусом `in_progress`. Просроченные даты допустимы: проект поддерживает учёт просроченных задач. Проверки роли исполнителя, разрешений, переходов статуса и обязательной причины возврата с ревью выполняются с учётом состояния БД; триггеры PostgreSQL обеспечивают их в транзакции.

В Swagger войдите через `POST /auth/login` и передайте JWT через **Authorize**. В учебной базе `admin` управляет проектами, `olga` руководит проектом 1, а `anna` выполняет задачи в проекте 1. Задача создаётся в статусе `todo`. При возврате задачи из `in_review` в `in_progress` руководитель передаёт `review_reason`. PostgreSQL сохраняет причину в комментарии и записывает историю перехода в той же транзакции.

## Бизнес-операции проверки задач

`POST /tasks/{task_id}/transitions` принимает одно из трёх действий и возвращает обновлённую задачу (200).

| Действие | Тело запроса | Кто выполняет | Переход |
| --- | --- | --- | --- |
| Отправить на проверку | `{"action":"submit_review"}` | Назначенный исполнитель | `in_progress → in_review` |
| Принять | `{"action":"approve_review"}` | Руководитель проекта | `in_review → done` |
| Вернуть на доработку | `{"action":"request_changes","reason":"Добавить тесты"}` | Руководитель проекта | `in_review → in_progress` |

Для демонстрации создайте задачу в проекте 1 с `assignee_id=3` под сеансом руководителя. Под сеансом исполнителя переведите её в работу через `PATCH /tasks/{id}` с телом `{"status":"in_progress"}` и отправьте на проверку. Под сеансом руководителя верните её с причиной. Затем повторно отправьте на проверку под исполнителем и примите под руководителем.

- FastAPI проверяет тело запроса до входа в операцию записи. Пустая причина возврата и неизвестное действие возвращают 400.
- Сервис блокирует строку задачи через `SELECT … FOR UPDATE`. Проверки текущего статуса, роли и исполнителя происходят после блокировки и до изменений. Нарушение прав возвращает 403 `task_action_forbidden`, а неподходящее состояние — 409 `task_status_conflict`. После 409 перечитайте задачу.
- Триггер PostgreSQL сохраняет историю в `task_changes`, а при возврате также сохраняет причину в `task_comments`. Изменение статуса, история и комментарий фиксируются вместе. Ошибка записи приводит к откату всех этих изменений.
- После успешного commit сервер пишет INFO-событие с ID задачи, ID автора и сменой статуса. Причина возврата хранится в комментарии.
- PUT/PATCH продолжают поддерживать те же переходы со своим форматом запроса и прежними кодами ошибок. Валидация переходов, блокировка и журнал используются и при сохранении из существующего фронтенда.

Два параллельных решения по одной задаче на проверке выполняются последовательно. Первый запрос меняет статус, а второй после получения блокировки читает новый статус и получает 409. Используется пессимистическая блокировка, поэтому повтор запроса по правилам оптимистической блокировки здесь не требуется. [Блокировки строк в PostgreSQL](https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS)

Запустите `.\.venv\Scripts\python.exe -m pytest tests/test_task_workflow.py -q` для проверки правил, отката после записи связанных данных и параллельных HTTP-запросов через отдельные соединения PostgreSQL.

## Коллекция Postman

Для прогона запустите `scripts/demo_server.py` или подготовьте отдельную тестовую базу со схемой, данными и миграциями по инструкции выше. Коллекции CRUD и отчётов начинают с входа в учебные аккаунты и сохраняют JWT на время прогона.

В Postman импортируйте [Task Tracker CRUD.postman_collection.json](postman/Task%20Tracker%20CRUD.postman_collection.json). В переменной коллекции `base_url` укажите адрес запущенного API и выполните **Run collection** в исходном порядке. Коллекция сохраняет ID созданных записей, проверяет их обновление и удаляет их в рамках прогона.

Коллекция CRUD проверяет вход, фильтрацию, поиск, статистику, рейтинг проектов и пагинацию. Общий тест проверяет `ErrorResponse` для всех ответов с ошибками. CRUD-сценарии проверяют коды `400/401/403/404/409`, включая ошибки бизнес-правил PostgreSQL.

Ту же коллекцию можно запустить из корня проекта через Postman CLI или Newman. [Документация Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-run-collection), [документация Newman](https://learning.postman.com/docs/reference/newman-cli/installing-running-newman).

```powershell
npx --yes --package=postman-cli -- postman collection run 'postman/Task Tracker CRUD.postman_collection.json'
npx --yes newman@6.2.2 run 'postman/Task Tracker CRUD.postman_collection.json'
```

## Автоматические тесты

Запустите PostgreSQL и установите зависимости для разработки:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q --tb=short
```

Тесты создают отдельную базу `task_tracker_test_<uuid>` на сервере из `DATABASE_URL`, загружают SQL-схему и свежие тестовые данные, а затем удаляют её. Роль подключения должна иметь право `CREATEDB`. Данные рабочей базы не меняются. Каждый тест выполняется в откатываемой транзакции. Проверяются три списка, все поля сортировки, доступность записей и метаданных, некорректные параметры, схемы входных данных, единый формат ошибок, переходы статуса и описание OpenAPI.

Для полного прогона Postman на такой же отдельной базе установите Node.js с `npx` и выполните:

```powershell
$env:RUN_POSTMAN = '1'
python -m pytest tests/test_postman.py -q -s --tb=short
Remove-Item Env:RUN_POSTMAN
```

Проверка сама запускает тестовый HTTP-сервер на свободном порту и Newman 6.2.2, затем останавливает сервер и удаляет временную базу. При первом запуске Newman загружается через `npx`.

## Фильтрация и поиск

Все параметры необязательны. Условия разных фильтров объединяются через AND. Параметр `search` ищет подстроку через ILIKE хотя бы в одном из двух полей. Символы `%`, `_` и `/` в строке поиска воспринимаются буквально.

| Список | Фильтры | Поля для `search` |
| --- | --- | --- |
| `GET /users/` | `is_admin`, `is_active`, `project_id` (действующее участие) | `login`, `display_name` |
| `GET /projects/` | `name` (точное совпадение), `member_id` (действующее участие), `has_tasks` | `name`, `description` |
| `GET /tasks/` | `project_id`, `assignee_id`, `status`, `priority`, диапазон `due_from` и `due_to` по сроку | `title`, `description` |

Границы срока включительны. Можно передать одну границу или обе. Укажите время с часовым поясом, например `2026-12-01T00:00:00Z`. Обратный диапазон возвращает HTTP 400. Ответ содержит число совпадений после применения фильтров, поиска и проверки доступа. Затем API сортирует совпадения и выдаёт запрошенную страницу.

```http
GET /tasks/?project_id=1&priority=high&search=api&sort_by=due_at&sort_order=desc&page=1&per_page=5
```

## Статистика и отчёт

Все три маршрута требуют Bearer JWT с ролью менеджера или администратора. Администратор получает данные по всем проектам, менеджер — по проектам с действующим участием.

| Запрос | Результат |
| --- | --- |
| `GET /stats/summary` | Число видимых проектов, сумма задач и среднее число задач на проект. Проекты без задач входят в знаменатель. Если проектов нет, среднее равно `null`. |
| `GET /stats/tasks-by-status` | Число задач в каждой непустой группе по статусу. При отсутствии задач возвращается `[]`. |
| `GET /reports/top-projects?limit=5` | Рейтинг проектов по числу задач с названием, ID и количеством. При равенстве выше проект с меньшим ID. По умолчанию выдаются 5 строк, допустимо 1–100. |

На свежем наборе данных администратор получает `{"total_projects":2,"total_tasks":8,"avg_tasks_per_project":4.0}`. Руководитель первого проекта видит один проект с шестью задачами.

## Индексы и EXPLAIN ANALYZE

Для существующей базы запустите миграцию через psql, указав свои параметры подключения. Для новой базы миграция уже включена в команду установки выше.

```powershell
psql -X -h 127.0.0.1 -p 55439 -U task_tracker_dev -d task_tracker_dev -v ON_ERROR_STOP=1 -f migrations/001_search_indexes.up.sql
psql -X -h 127.0.0.1 -p 55439 -U task_tracker_dev -d task_tracker_dev -v ON_ERROR_STOP=1 -f scripts/explain_search.sql
```

Для отката выполните `migrations/001_search_indexes.down.sql`. Миграция добавляет пять GIN-индексов с `pg_trgm`, дополняя существующий индекс заголовка задачи. Это покрывает обе стороны каждого поискового OR. Исходная схема также содержит составные индексы по проекту, статусу, приоритету, исполнителю и сроку задач.

В измерении на временной копии структуры проектов было 30 000 строк и 30 совпадений по подстроке `marker`. До добавления индексов PostgreSQL выбрал Seq Scan, проверил 310 локальных буферов и выполнил запрос за 23,674 мс. С индексами план объединил два Bitmap Index Scan через BitmapOr, обратился к 52 буферам и вернул те же 30 строк за 0,097 мс. Это измерение одного селективного поиска. На малых таблицах или для частого слова планировщик может выбрать последовательное сканирование.

## Примеры запросов SQLAlchemy

Фильтры добавляются к базовому `select()` до подсчёта `total`, сортировки и пагинации. Например, задачи проекта с определённым статусом и исполнителем:

```python
from sqlalchemy import func, select
from app.models import Project, Task

statement = select(Task).where(
    Task.project_id == project_id,
    Task.status == "in_progress",
    Task.assignee_id == assignee_id,
)
# Нечувствительный к регистру поиск подстроки; %, _ и escape-символ экранируются.
statement = statement.where(Task.title.icontains(search, autoescape=True))
```


`JOIN` связывает строки таблиц, `LEFT OUTER JOIN` сохраняет проекты без задач. `GROUP BY` формирует группы, а `count`, `min`, `max`, `sum`, `avg` вычисляют агрегаты. Пример количества задач в каждом проекте, включая проекты с нулём задач:

```python
statement = (
    select(Project.project_id, Project.name, func.count(Task.task_id).label("task_count"))
    .outerjoin(Task, Task.project_id == Project.project_id)
    .group_by(Project.project_id, Project.name)
)
```

Здесь нужен `count(Task.task_id)`: `count(*)` посчитал бы также строку проекта без задачи. `WHERE` фильтрует строки до группировки, `HAVING` — результаты группировки, например `.having(func.count(Task.task_id) >= 3)`. [WHERE и JOIN](https://docs.sqlalchemy.org/en/20/tutorial/data_select.html#the-where-clause), [GROUP BY, HAVING и агрегаты](https://docs.sqlalchemy.org/en/20/tutorial/data_select.html#aggregate-functions-with-group-by-having).

## Подготовка к следующему занятию

В SQLAlchemy блок `with session.begin():` фиксирует изменения при успешном завершении и откатывает их при исключении. `flush()` отправляет накопленные изменения в базу внутри текущей транзакции. Это позволяет получить ID новой записи и использовать его в следующей операции до общего коммита. [Транзакции SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html).

Сценарий для следующей работы — передача открытых задач при выходе исполнителя из проекта. В одной транзакции руководитель блокирует записи участников и затронутых задач, проверяет роль нового исполнителя, переназначает задачи и завершает прежнее участие. Если одна из проверок не пройдена, вся операция откатывается вместе с историей переназначений.
