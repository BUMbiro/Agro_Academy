# 👨‍🌾 Фермерская академия (AgroAcademy) 🎓

[![Checks](https://github.com/BUMbiro/Agro_Academy/actions/workflows/checks.yml/badge.svg)](https://github.com/BUMbiro/Agro_Academy/actions/workflows/checks.yml)

**Фермерская академия** — учебный REST API образовательной платформы, созданный в рамках домашних
заданий по **Django REST Framework**. Проект позволяет создавать курсы и уроки для фермеров и
агробизнеса (ФГИС, декларации, агрономия), оформлять подписки и продавать материалы с
онлайн-оплатой через **Stripe**. Фоновые задачи выполняются через **Celery**, расписание — через
**celery-beat**, брокер — **Redis**.

---

## 🚀 Функционал

- **Пользователи** — CRUD через `ModelViewSet`, регистрация, редактирование профиля, история платежей.
- **Курсы** — CRUD через `ModelViewSet`: цена, количество уроков, вложенный список уроков, подписка.
- **Уроки** — CRUD через `Generic`-классы: привязка к курсу, цена, ссылка на видео.
- **Платежи** — ручные платежи (только админ), фильтрация, сортировка, статусы.
- **Онлайн-оплата (Stripe)** — продукт → цена (в копейках) → Checkout-сессия → ссылка на оплату;
  проверка статуса через Session Retrieve.
- **Документация API** — OpenAPI 3 на **drf-spectacular**: Swagger UI, ReDoc и сама схема.
  Описаны все эндпоинты, параметры, ответы и ошибки.
- **JWT-авторизация** — получение и обновление токенов (`access`/`refresh`).
- **Роли** — модераторы (видят и редактируют всё, но не создают и не удаляют) и владельцы
  (работают только со своими объектами).
- **Подписки** — подписка на обновления курса и отписка от них (поле `is_subscribed`).
- **Рассылка об обновлениях** — подписчикам курса уходит письмо через Celery. Не чаще раза в 4 часа;
  накопленные обновления уходят периодической задачей.
- **Блокировка неактивных пользователей** — периодическая задача celery-beat блокирует пользователей,
  которые не заходили больше одного календарного месяца (`is_active = False`). Администраторы не блокируются.
- **Валидация** — ссылки на видео принимаются только с YouTube (проверка хоста по белому списку).
- **Пагинация** — кастомный пагинатор (`page`, `page_size`, максимум 50).
- **Оптимизация** — `select_related`, `prefetch_related`, `Prefetch` для подписок, индексы в БД.
- **Защита от злоупотреблений** — лимит 10 запросов на создание платёжной сессии в минуту.
- **Качество кода** — `flake8` без замечаний, `coverage` для контроля покрытия.
- **CI** — GitHub Actions: линтер, тесты на PostgreSQL и замер покрытия при каждом push.

---

## 📚 Документация API

| Адрес | Что это |
|---|---|
| http://127.0.0.1:8000/api/docs/ | **Swagger UI** — можно отправлять запросы прямо из браузера |
| http://127.0.0.1:8000/api/redoc/ | **ReDoc** — удобно читать |
| http://127.0.0.1:8000/api/schema/ | **OpenAPI-схема** (YAML) |

**Как авторизоваться в Swagger:**

1. `POST /api/token/` → тело `{"email": "...", "password": "..."}` → скопируйте `access`.
2. Нажмите кнопку **Authorize** и вставьте токен **без** слова `Bearer` (префикс добавляется сам).
3. Токен сохраняется после перезагрузки страницы (`persistAuthorization`).

Проверить схему на ошибки (вывод должен быть пустым):

```bash
python manage.py spectacular --validate --file schema.yml
```

---

## 🔒 Права доступа

### Курсы и уроки

| Действие | Кто может |
|---|---|
| Любой запрос анонима | ❌ никто (401) |
| Список (`GET /courses/`, `GET /lessons/`) | владелец видит **только свои**, модератор видит **все** |
| Детальный просмотр | владелец или модератор (иначе 403) |
| Создание | авторизованный, **не модератор** |
| Редактирование | владелец или модератор |
| Удаление | только владелец (модератор не может) |
| Подписка / отписка | любой авторизованный, в том числе на чужой курс |

- Урок можно добавить только в **свой** курс (иначе 400).
- Ссылка на видео: хост сравнивается с белым списком (`youtube.com`, `www.youtube.com`,
  `m.youtube.com`, `youtu.be`). Адреса вида `youtube.com.example.com` или
  `youtube.com@evil.com` отклоняются.

### Пользователи

- **Регистрация** (`POST /api/users/`) и **получение токенов** доступны без авторизации.
- **Профиль**: просматривать можно любой, редактировать только свой (админ может любой).
  История платежей в чужом профиле скрыта.
- **Удаление пользователей** — только админ (`is_staff`).

### Платежи

| Действие | Кто может |
|---|---|
| `GET /payments/`, `GET /payments/<id>/` | только **свои** платежи; админ — все |
| `POST /payments/checkout/` | любой авторизованный (кроме автора материала и повторной оплаты) |
| `GET /payments/<id>/status/` | только владелец платежа или админ |
| `GET /payments/success/`, `GET /payments/cancel/` | без авторизации (сюда возвращает Stripe) |
| `POST/PUT/PATCH/DELETE /payments/...` | только админ (ручные платежи) |

> Список платежей закрыт специально: там суммы и ссылки на оплату, публичными они быть не должны.
> Чужой платёж отдаёт **404**, а не 403 — так не раскрывается само существование записи.

---

## 📬 Рассылка об обновлениях курса

Когда владелец или модератор меняет курс (`PUT/PATCH /api/courses/<id>/`), меняет урок
(`PUT/PATCH /api/lessons/<id>/update/`) или создаёт новый урок (`POST /api/lessons/create/`),
проверяется время последней рассылки курса (`last_notified_at`):

- С последней рассылки прошло **4 часа и более** (или рассылок не было) — письмо ставится
  в очередь сразу, время рассылки сохраняется.
- С последней рассылки прошло **меньше 4 часов** — письмо сейчас не уходит, курс получает
  отметку `has_pending_notification`. Задача `materials.tasks.send_pending_course_notifications`
  каждые 30 минут проверяет такие курсы и отправляет накопленное уведомление, когда срок выйдет.
- Изменение урока обновляет `updated_at` курса, поэтому подписчики узнают и о новых уроках.
- Письмо уходит **только после коммита транзакции**: если обновление не прошло валидацию, письма нет.
- Письма отправляются только **активным** подписчикам, каждому отдельным сообщением.
- Параллельные запросы не приводят к двум рассылкам: курс блокируется на время проверки
  (`select_for_update`).
- Отправка выполняется в воркере Celery, поэтому ответ API не ждёт почтового сервера.
- Каждый подписчик получает отдельную задачу Celery (`materials.tasks.send_course_update_email`).
  Если SMTP подвёл на одном адресе, повторяется только это письмо, остальные не отправляются повторно.

---

## ⏰ Периодические задачи (celery-beat)

| Задача | Расписание | Что делает |
|---|---|---|
| `materials.tasks.send_pending_course_notifications` | каждые 30 минут | Отправляет отложенные рассылки, по которым прошло 4 часа с прошлой отправки |
| `users.tasks.deactivate_inactive_users` | каждый день в 03:00 (Europe/Moscow) | Блокирует пользователей, которые не заходили больше `INACTIVE_USER_MONTHS` календарных месяцев |

- Календарный месяц: порог считается от текущей даты в Europe/Moscow. Например, 31 марта минус
  один месяц — 28 февраля.
- Если у пользователя не было входа (`last_login` пуст), для проверки берётся дата регистрации.
- Администраторы (`is_staff` и `is_superuser`) не блокируются.
- Таймзона Celery и Django совпадает (`TIME_ZONE = 'Europe/Moscow'`, `CELERY_TIMEZONE = TIME_ZONE`),
  поэтому время расписания одинаково в обоих местах.
- Заблокированный пользователь не получает новый токен: `TokenObtainPairSerializer` отклоняет неактивных.

---

## 💳 Онлайн-оплата (Stripe)

### Подключение

1. Зарегистрируйтесь: https://dashboard.stripe.com/register
   Подтверждать аккаунт не нужно — он остаётся в **тестовом режиме**.
2. Откройте https://dashboard.stripe.com/test/apikeys и скопируйте **Secret key** (`sk_test_...`).
3. Пропишите ключ в `.env`:

```env
STRIPE_SECRET_KEY=sk_test_ваш_ключ
STRIPE_CURRENCY=rub
STRIPE_MIN_AMOUNT=50
```

### Сценарий оплаты

1. Автор создаёт курс с ценой: `POST /api/courses/` → `{"title": "...", "price": "1500.00"}`.
2. Другой пользователь запрашивает оплату:

```http
POST /api/payments/checkout/
Authorization: Bearer <access>

{"course": 1}
```

3. В ответе приходит платёж со ссылкой `payment_link` — на неё нужно перенаправить пользователя:

```json
{
  "id": 5,
  "user": 2,
  "payment_date": "2026-11-25T12:00:00+03:00",
  "course": 1,
  "course_title": "ФГИС Росаккредитация",
  "lesson": null,
  "lesson_title": null,
  "amount": "1500.00",
  "payment_method": "stripe",
  "payment_method_display": "Онлайн-оплата (Stripe)",
  "status": "pending",
  "status_display": "Ожидает оплаты",
  "payment_link": "https://checkout.stripe.com/c/pay/cs_test_...",
  "link_expires_at": "2026-11-26T12:00:00+03:00",
  "stripe_product_id": "prod_RxYz123",
  "stripe_price_id": "price_1QaBcD",
  "stripe_session_id": "cs_test_..."
}
```

4. Оплатите тестовой картой (срок — любая будущая дата, CVC — любые 3 цифры):

| Карта | Результат |
|---|---|
| `4242 4242 4242 4242` | ✅ успешная оплата |
| `4000 0025 0000 3155` | 🔐 требует 3-D Secure |
| `4000 0000 0000 9995` | ❌ отказ: недостаточно средств |

5. Stripe вернёт пользователя на `/api/payments/success/?session_id=...` — статус платежа
   **обновится автоматически**. Проверить вручную: `GET /api/payments/<id>/status/`.

### Что происходит под капотом

`POST /api/payments/checkout/` вызывает три эндпоинта Stripe подряд:

| Шаг | Метод Stripe | Что сохраняем у себя |
|---|---|---|
| 1. Создание продукта | `products.create` | `stripe_product_id` |
| 2. Создание цены | `prices.create` (сумма × 100) | `stripe_price_id` |
| 3. Создание сессии | `checkout.sessions.create` (передаём `price_id`) | `stripe_session_id`, `payment_link`, `link_expires_at` |

- Все обращения к Stripe лежат в **`users/services.py`**. Функции возвращают обычные словари,
  View о SDK ничего не знает.
- Ошибки Stripe не выходят наружу как 500: они превращаются в `StripeServiceError`
  с понятным текстом и кодом **502** (Stripe отклонил запрос) или **503** (сервис недоступен /
  не задан ключ).
- **Сумму клиент не передаёт** — она берётся из цены курса/урока на сервере.
- Повторное нажатие «Оплатить» не создаёт новую сессию: пока старая ссылка активна,
  возвращается она (ответ 200).
- Нельзя оплатить собственный материал, бесплатный материал, сумму ниже минимума Stripe
  и уже оплаченный курс.

---

## 🧪 Тесты

В проекте **159 тестов** (`APITestCase` + `SimpleTestCase` + `TestCase`):

| Файл | Тестов | Что покрыто |
|---|---|---|
| `materials/tests.py` | 59 | CRUD курсов и уроков, права (владелец / чужой / модератор), валидация YouTube, подписки, запрет урока в чужом курсе |
| `materials/test_notifications.py` | 21 | Рассылка при обновлении курса, уроков и при создании урока, правило 4 часов, отложенные рассылки, отдельное письмо каждому подписчику, пропуск неактивных и пустых адресов |
| `users/tests.py` | 39 | Регистрация, профиль, JWT, права на платежи, фильтры и сортировка, скрытие истории платежей |
| `users/test_stripe.py` | 27 | Сервисный слой Stripe (на моках), сквозной сценарий «продукт → цена → сессия», `checkout`, `status`, `success`/`cancel`, ошибки Stripe |
| `users/test_tasks.py` | 10 | Блокировка неактивных пользователей: календарный месяц, границы порога, администраторы, возвращаемое количество |
| `config/tests.py` | 3 | Доступность схемы, Swagger UI и ReDoc |

Запросы к Stripe в тестах **замоканы** — сеть не нужна, CI не зависит от внешнего сервиса.
Проверяется в том числе, что в Stripe уходит сумма в **копейках** (`1500.00 → 150000`)
и правильный `price_id`.

Celery в тестах работает в режиме eager (`CELERY_TASK_ALWAYS_EAGER = True`): задачи выполняются
синхронно внутри теста, Redis и воркер не нужны. Письма в тестах уходят в `mail.outbox`.

**Запуск:**

```bash
python manage.py test
```

В тестовом режиме используется быстрый `MD5PasswordHasher` (см. `config/settings.py`),
поэтому прогон занимает несколько секунд. Можно ещё быстрее — в параллель:

```bash
python manage.py test --parallel
```

### 📊 Покрытие

Готовые отчёты лежат в репозитории:
- `coverage.txt` — текстовый отчёт;
- `htmlcov/index.html` — HTML-отчёт.

```bash
coverage erase
coverage run --source=. manage.py test
coverage report -m | Set-Content -Encoding ascii coverage.txt
coverage html
```

> В PowerShell используйте `coverage report -m | Set-Content -Encoding ascii coverage.txt`,
> иначе файл сохранится в UTF-16.

> Миграции, тесты, `manage.py`, `asgi.py`, `wsgi.py` и служебные скрипты исключены из подсчёта
> (см. `.coveragerc`).

### 🔍 Проверка стиля

```bash
flake8 .
```

Вывод должен быть пустым. Настройки лежат в `.flake8` (лимит строки — 120 символов, миграции
и виртуальное окружение исключены).

---

## ⚙️ CI (GitHub Actions)

Workflow `.github/workflows/checks.yml` запускается при каждом push и pull request:

1. Поднимает контейнер **PostgreSQL 17** как service.
2. Ставит зависимости из `requirements.txt` и `requirements-dev.txt`.
3. Запускает `flake8 .` (линтер).
4. Запускает `python manage.py test` (159 тестов). Redis в CI не нужен: задачи выполняются
   в eager-режиме.
5. Считает покрытие через `coverage report -m`.

Переменные окружения (`SECRET_KEY`, `DB_*`, `STRIPE_SECRET_KEY`) передаются через `env:`
в workflow, поэтому `.env` в CI не нужен. Статус последнего запуска виден по бейджу вверху
страницы.

---

## 🛠 Технологический стек

- **Python 3.12**
- **Django 6.1.3**
- **Django REST Framework 3.18.3**
- **drf-spectacular 0.30.0** — документация OpenAPI 3 (Swagger UI, ReDoc)
- **stripe 17.1.0** — онлайн-оплата (современный `StripeClient`)
- **djangorestframework-simplejwt 5.5.1** — JWT-авторизация
- **django-filter 25.2** — фильтрация `queryset`
- **Celery 5.5.3** — фоновые задачи (рассылка писем, блокировка пользователей)
- **celery-beat** — периодические задачи по расписанию (входит в Celery)
- **python-dateutil 2.9.0.post0** — календарные месяцы в `relativedelta`
- **Redis 5.2.1** (клиент Python) + сервер **Redis 7** — брокер сообщений Celery
- **psycopg 3.3.9** (`psycopg[binary]`) — драйвер PostgreSQL
- **coverage 7.5.1** — анализ покрытия тестами
- **flake8** — проверка соответствия PEP 8
- **GitHub Actions** — CI: линтер, тесты, покрытие
- **PostgreSQL 17** — база данных
- **Pillow 13.0.0** — изображения (превью, аватары)
- Чтение `.env` — собственный мини-парсер в `config/settings.py`

> Используется **psycopg 3**, а не psycopg2: psycopg2 падает с `UnicodeDecodeError`
> на русскоязычных сообщениях PostgreSQL в Windows и вместо реальной ошибки показывает
> набор символов. psycopg 3 в такой ситуации корректно выводит причину.

---

## 📦 Установка и запуск

### 1. Клонируйте репозиторий

```bash
git clone https://github.com/BUMbiro/Agro_Academy.git
cd Agro_Academy
```

### 2. Создайте и активируйте виртуальное окружение

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux
```

### 3. Установите зависимости

```bash
pip install -r requirements.txt
```

Для разработки (линтер и покрытие) дополнительно:

```bash
pip install -r requirements-dev.txt
```

### 4. Создайте пользователя и базу PostgreSQL

В `psql` под суперпользователем `postgres`:

```sql
CREATE USER agro_academy_user WITH LOGIN PASSWORD 'ваш_пароль' CREATEDB;

CREATE DATABASE agro_academy
    WITH OWNER = agro_academy_user
         ENCODING = 'UTF8'
         TEMPLATE = template0;
```

> `CREATEDB` нужен, чтобы `python manage.py test` мог создать тестовую БД.
> `TEMPLATE = template0` нужен на Windows с русской локалью — иначе PostgreSQL
> откажется создавать базу в UTF8.
>
> Если роль и база уже были созданы ранее, пароль задаётся отдельно:
> `ALTER ROLE agro_academy_user WITH LOGIN PASSWORD 'ваш_пароль' CREATEDB;`

### 5. Настройте переменные окружения

```bash
cp .env.template .env    # Windows: copy .env.template .env
```

Пример `.env`:

```env
SECRET_KEY=длинная_случайная_строка_не_короче_32_символов
DEBUG=True

ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=agro_academy
DB_USER=agro_academy_user
DB_PASSWORD=ваш_пароль
DB_HOST=localhost
DB_PORT=5432

# Stripe (тестовый режим)
STRIPE_SECRET_KEY=sk_test_ваш_ключ
STRIPE_CURRENCY=rub
STRIPE_MIN_AMOUNT=50
STRIPE_SUCCESS_URL=
STRIPE_CANCEL_URL=

# Redis (брокер Celery)
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=

# Почта (по умолчанию — в консоль воркера)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DEFAULT_FROM_EMAIL=Фермерская академия <noreply@agroacademy.local>

# Календарных месяцев без входа до блокировки
INACTIVE_USER_MONTHS=1
```

> Значения пишутся **без кавычек и без пробелов** — парсер в `settings.py` снимает только
> пробелы по краям, кавычки останутся частью пароля.
> `.env` добавлен в `.gitignore`, реальные секреты в репозиторий не попадают.

**Переменные Stripe:**

| Переменная | Назначение |
|---|---|
| `STRIPE_SECRET_KEY` | Секретный ключ тестового режима. Без него `checkout` вернёт 503 |
| `STRIPE_CURRENCY` | Валюта, по умолчанию `rub` |
| `STRIPE_MIN_AMOUNT` | Минимальная сумма онлайн-оплаты в рублях (по умолчанию 50) |
| `STRIPE_SUCCESS_URL` / `STRIPE_CANCEL_URL` | Адреса возврата. Пусто = строятся автоматически |

**Переменные Redis и Celery:**

| Переменная | Назначение |
|---|---|
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB` | Адрес и номер базы Redis (брокер Celery). По умолчанию `localhost:6379/0` |
| `REDIS_PASSWORD` | Пароль Redis. Пусто, если Redis без пароля. Спецсимволы кодируются автоматически |

**Переменные почты и блокировки:**

| Переменная | Назначение |
|---|---|
| `EMAIL_BACKEND` | По умолчанию письма выводятся в консоль (в лог воркера). Для реальной отправки укажите SMTP-бэкенд |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | Параметры SMTP-сервера |
| `DEFAULT_FROM_EMAIL` | Адрес отправителя писем |
| `INACTIVE_USER_MONTHS` | Сколько календарных месяцев без входа до блокировки (по умолчанию 1) |

`SECRET_KEY` короче 32 символов вызовет предупреждение `InsecureKeyLengthWarning` от PyJWT.
Сгенерировать нормальный:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 6. Проверьте подключение к базе (по желанию)

```bash
python check_db.py
```

Скрипт берёт параметры из вашего `settings.py` и проверяет два подключения: к служебной базе
`postgres` (сервер + логин + пароль) и к рабочей `agro_academy` (существует ли она).
Нужно увидеть `[OK]` два раза.

### 7. Выполните миграции

```bash
python manage.py migrate
```

### 8. Загрузите фикстуры

```bash
python manage.py loaddata groups
python manage.py loaddata payments
```

- `groups.json` создаёт группу **Moderator**. Чтобы сделать пользователя модератором,
  добавьте его в эту группу через админку.
- `payments.json` создаёт 4 платежа со статусом `paid`. Для него в базе уже должны быть
  пользователи с ID 1–2, курсы с ID 1–2 и уроки с ID 2 и 4.

### 9. Создайте суперпользователя

```bash
python manage.py createsuperuser
```

> Django спросит **Email** (а не `username`): в кастомной модели `User` задано
> `USERNAME_FIELD = 'email'`.

### 10. Запустите Redis

Redis нужен только для Celery. Удобнее всего поднять его в Docker (на Windows можно и через WSL):

```bash
docker run -d --name redis -p 6379:6379 redis:7
```

Проверка: `docker exec -it redis redis-cli ping` должен ответить `PONG`.

### 11. Запустите сервер и Celery

Нужно три терминала, все с активированным `.venv`:

```bash
# Терминал 1: Django
python manage.py runserver

# Терминал 2: воркер Celery (на Windows обязателен пул solo)
celery -A config worker -l info --pool=solo

# Терминал 3: планировщик celery-beat
celery -A config beat -l info
```

- API: 👉 http://127.0.0.1:8000/api/
- Документация: 👉 http://127.0.0.1:8000/api/docs/
- Админка: 👉 http://127.0.0.1:8000/admin/

> Для запросов к курсам, урокам и платежам нужен заголовок `Authorization: Bearer <access_token>`.

---

## 🔎 Проверка Celery

**1. Beat видит расписание.** В логе терминала 3 при старте celery beat должны быть записи
о задачах `materials.tasks.send_pending_course_notifications` (каждые 30 минут) и
`users.tasks.deactivate_inactive_users` (каждый день в 03:00 по Europe/Moscow).

**2. Ручной запуск блокировки без ожидания расписания.** Задача выполняется в текущем процессе,
результат печатается сразу:

```bash
python manage.py shell -c "from users.tasks import deactivate_inactive_users as t; print(t())"
```

Команда возвращает число заблокированных пользователей. Чтобы запустить задачу через воркер,
используйте `t.delay()`: результат виден в логе воркера (`CELERY_RESULT_BACKEND` в проекте не задан).

**3. Рассылка при обновлении курса.**

- Подпишитесь на курс под другим пользователем: `POST /api/courses/<id>/subscribe/`.
- Сделайте так, чтобы последняя рассылка была «давно», через shell:

```bash
python manage.py shell -c "from datetime import timedelta; from django.utils import timezone; from materials.models import Course; Course.objects.filter(pk=1).update(last_notified_at=timezone.now() - timedelta(hours=5))"
```

- Измените курс через Swagger (`PATCH /api/courses/<id>/`).
- В логе воркера появится письмо (console-бэкенд печатает его целиком) и строка `Task ... succeeded`.
- Сразу повторите изменение: письма не будет, курс получит отметку `has_pending_notification`.
- Чтобы проверить отложенную рассылку, снова сдвиньте `last_notified_at` на 5 часов назад.
  Через 30 минут beat отправит накопленное уведомление, либо запустите задачу вручную:

```bash
python manage.py shell -c "from materials.tasks import send_pending_course_notifications as t; print(t())"
```

---

## 📁 Структура проекта

```text
Agro_Academy/
├── .github/
│   └── workflows/
│       └── checks.yml          # CI: PostgreSQL, flake8, тесты, покрытие
├── users/                      # Пользователи и платежи
│   ├── fixtures/
│   │   ├── groups.json         # Группа Moderator
│   │   └── payments.json       # 4 тестовых платежа
│   ├── migrations/
│   ├── admin.py                # UserAdmin, PaymentAdmin
│   ├── apps.py
│   ├── managers.py             # UserManager (создание по email)
│   ├── models.py               # User (AbstractBaseUser), Payment (+ статусы, Stripe-поля)
│   ├── permissions.py          # is_moderator, IsModerator, IsNotModerator, IsOwner,
│   │                           # IsOwnerOrModerator, IsProfileOwner
│   ├── serializers.py          # UserSerializer, PaymentSerializer, PaymentCheckoutSerializer,
│   │                           # PaymentStatusSerializer, JWT-сериализаторы
│   ├── services.py             # 🔌 сервисный слой Stripe (продукт → цена → сессия)
│   ├── tasks.py                # ⏰ Celery: письма подписчикам (по одной задаче на адрес) и отложенные рассылки
│   ├── test_stripe.py          # 27 тестов Stripe и онлайн-оплаты (на моках)
│   ├── test_tasks.py           # 10 тестов блокировки пользователей
│   ├── tests.py                # 39 тестов (JWT, регистрация, права, платежи)
│   ├── urls.py                 # Роутер + эндпоинты JWT
│   └── views.py                # UserViewSet, PaymentViewSet (+ checkout, status, success, cancel)
├── materials/                  # Курсы, уроки, подписки
│   ├── migrations/
│   ├── admin.py                # CourseAdmin, LessonAdmin, SubscriptionAdmin
│   ├── apps.py
│   ├── constants.py            # COURSE_NOTIFICATION_COOLDOWN (4 часа)
│   ├── models.py               # Course (+ updated_at, last_notified_at, has_pending_notification),
│   │                           # Lesson (с ценой), Subscription
│   ├── paginators.py           # CustomPagination
│   ├── serializers.py          # CourseSerializer (is_subscribed), LessonSerializer
│   ├── services.py             # решение «отправить сейчас или отложить»
│   ├── tasks.py                # ⏰ Celery: письма подписчикам и отложенные рассылки
│   ├── test_notifications.py   # 21 тестов рассылки
│   ├── tests.py                # 59 тестов (CRUD, права, валидация YouTube, подписки)
│   ├── urls.py                 # Роутер + Generic-классы
│   ├── validators.py           # validate_youtube_url (urlparse + белый список)
│   └── views.py                # CourseViewSet (+ subscribe), Lesson*APIView
├── config/                     # Настройки проекта
│   ├── __init__.py             # Подключение Celery при старте Django
│   ├── celery.py               # ⏰ инстанс Celery
│   ├── openapi.py              # Общие элементы схемы: ErrorDetailSerializer, error_responses()
│   ├── settings.py             # PostgreSQL, DRF, JWT, Stripe, Redis, Celery, почта
│   ├── tests.py                # 3 теста: схема, Swagger UI, ReDoc
│   ├── urls.py                 # admin, /api/schema/, /api/docs/, /api/redoc/
│   ├── asgi.py
│   └── wsgi.py
├── htmlcov/                    # HTML-отчёт покрытия
├── .coveragerc                 # Настройки coverage
├── .editorconfig               # Единый стиль файлов в редакторе
├── .env.template               # Шаблон переменных окружения
├── .flake8                     # Настройки проверки стиля
├── .gitignore
├── check_db.py                 # Диагностика подключения к PostgreSQL
├── coverage.txt                # Текстовый отчёт покрытия
├── manage.py
├── README.md
├── requirements.txt            # Боевые зависимости
└── requirements-dev.txt        # Линтер и coverage для CI
```

---

## 🔗 Эндпоинты

### Документация
- `GET /api/schema/` — OpenAPI-схема (YAML)
- `GET /api/docs/` — Swagger UI
- `GET /api/redoc/` — ReDoc

### Авторизация
- `POST /api/token/` — получить `access` и `refresh` (email + password)
- `POST /api/token/refresh/` — обновить `access`

### Пользователи
- `GET /api/users/` — список
- `POST /api/users/` — регистрация (без авторизации)
- `GET /api/users/<id>/` — профиль (платежи видны только владельцу и админу)
- `PUT/PATCH /api/users/<id>/` — обновить (только свой профиль)
- `DELETE /api/users/<id>/` — удалить (только админ)

### Курсы
- `GET /api/courses/` — список (свои; модератор видит все)
- `POST /api/courses/` — создать (не модератор)
- `GET /api/courses/<id>/` — детальная (владелец или модератор)
- `PUT/PATCH /api/courses/<id>/` — обновить (владелец или модератор); при обновлении подписчикам может уйти письмо
- `DELETE /api/courses/<id>/` — удалить (только владелец)
- `POST /api/courses/<id>/subscribe/` — подписаться (любой авторизованный)
- `DELETE /api/courses/<id>/subscribe/` — отписаться

### Уроки
- `GET /api/lessons/` — список (свои; модератор видит все)
- `POST /api/lessons/create/` — создать в своём курсе (не модератор)
- `GET /api/lessons/<id>/` — детальная (владелец или модератор)
- `PUT/PATCH /api/lessons/<id>/update/` — обновить (владелец или модератор); обновляет курс и может вызвать рассылку
- `DELETE /api/lessons/<id>/delete/` — удалить (только владелец)

### Платежи
- `GET /api/payments/` — свои платежи (админ — все)
- `GET /api/payments/<id>/` — детальная (свой платёж или админ)
- `POST /api/payments/checkout/` — 💳 **оплатить курс или урок через Stripe**, вернёт `payment_link`
- `GET /api/payments/<id>/status/` — сверить статус со Stripe (Session Retrieve)
- `GET /api/payments/success/?session_id=...` — возврат после оплаты, статус обновляется сам
- `GET /api/payments/cancel/` — возврат при отмене оплаты
- `POST /api/payments/` — создать ручной платёж (только админ; статус по умолчанию `paid`)
- `PUT/PATCH /api/payments/<id>/` — обновить (только админ)
- `DELETE /api/payments/<id>/` — удалить (только админ)

**Фильтры и сортировка платежей:**
- `?user=<id>`, `?course=<id>`, `?lesson=<id>`
- `?payment_method=cash|transfer|stripe`, `?status=pending|paid|expired`
- `?ordering=payment_date` / `-payment_date` / `amount` / `-amount`

**Пагинация курсов и уроков:** `?page=<n>&page_size=<n>` (по умолчанию 10, максимум 50).

**Лимиты:** `POST /api/payments/checkout/` — не более 10 запросов в минуту на пользователя (иначе 429).

---

## 🗄 Модели

**Пользователи**
- `User (AbstractBaseUser)` — email (`USERNAME_FIELD`), password, phone, city, avatar,
  is_active, is_staff, date_joined, last_login. Поле `is_active` меняет периодическая задача.

**Материалы**
- `Course` — title, preview, description, video_url, price, owner (FK), created_at,
  updated_at (обновляется при каждом сохранении), last_notified_at (последняя рассылка),
  has_pending_notification (есть отложенное обновление).
- `Lesson` — course (FK → Course), title, description, preview, video_url, price,
  owner (FK), created_at.
- `Subscription` — user (FK), course (FK), created_at. Пара (user, course) уникальна.

**Платежи**
- `Payment` — user (FK), payment_date, course (FK, null), lesson (FK, null), amount,
  payment_method (`cash` / `transfer` / `stripe`), status (`pending` / `paid` / `expired`).
- Поля Stripe: `stripe_product_id`, `stripe_price_id`, `stripe_session_id`,
  `payment_link`, `link_expires_at`.
- Валидация: ровно один из `course`/`lesson` (`CheckConstraint` + `clean()` + валидация сериализатора).
- `stripe_session_id` уникален — одна сессия Stripe не может быть привязана к двум платежам.

Для всех моделей заданы `Meta` (`verbose_name`, `verbose_name_plural`), `__str__`,
индексы по `owner + created_at` (курсы, уроки) и по `user + course` (подписки).

---

## 🧪 Ручная проверка через Postman

- ✅ CRUD для курсов, уроков, пользователей и платежей
- ✅ JWT: получение и обновление токенов, запросы с `Bearer`
- ✅ Права: владелец, чужой пользователь, модератор, админ
- ✅ Подписка и отписка на курс
- ✅ Рассылка: изменение курса через 4+ часа после прошлой рассылки даёт письмо в логе воркера
- ✅ Отложенная рассылка: изменение в течение 4 часов после прошлой отправки уходит позже задачей beat
- ✅ Фильтры `?course=`, `?lesson=`, `?payment_method=`, `?status=`, `?user=`
- ✅ Сортировка `?ordering=payment_date` / `-payment_date` / `amount`
- ✅ Онлайн-оплата: `checkout` → `payment_link` → оплата тестовой картой → `status` = `paid`
- ✅ Swagger UI на `/api/docs/` с авторизацией через **Authorize**

---

## ❓ Частые проблемы

| Симптом | Причина и решение |
|---|---|
| `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xc2 in position 61` | Установлен **psycopg2**, он не может прочитать русское сообщение PostgreSQL (CP1251) и падает вместо показа причины. Установите `psycopg[binary]` |
| `ФАТАЛЬНО: пользователь ... не прошёл проверку подлинности (по паролю)` | Пароль в `.env` не совпадает с паролем роли: `ALTER ROLE agro_academy_user WITH LOGIN PASSWORD 'тот-же-пароль';` |
| `connection refused` (PostgreSQL) | Служба PostgreSQL не запущена: `Get-Service *postgres*`, затем `Start-Service postgresql-x64-17` |
| `connection refused` (Redis, Error 10061 / Error 111) | Redis не запущен. Проверьте `docker ps` или `redis-cli ping`, порт в `.env` должен совпадать с портом контейнера |
| `new encoding (UTF8) is incompatible with the encoding of the template database` | Создавайте базу с `TEMPLATE = template0` (см. шаг 4) |
| `checkout` возвращает 503 «Онлайн-оплата не настроена» | Не задан `STRIPE_SECRET_KEY` в `.env` |
| `checkout` возвращает 502 «Invalid currency» | Валюта не поддерживается для страны аккаунта: поставьте `STRIPE_CURRENCY=usd` и `STRIPE_MIN_AMOUNT=1` |
| 400 «Нельзя оплатить собственный материал» | Оплату нужно проверять от имени **другого** пользователя, не автора курса |
| 400 «Минимальная сумма онлайн-оплаты…» | Цена курса ниже `STRIPE_MIN_AMOUNT` |
| 400 «Материал бесплатный — оплата не требуется» | У курса/урока `price = 0` |
| 429 Too Many Requests | Сработал лимит 10 запросов в минуту на `checkout` |
| Swagger открывается, но запросы дают 401 | Не нажали **Authorize** или вставили токен вместе со словом `Bearer` |
| `InsecureKeyLengthWarning` от PyJWT | `SECRET_KEY` короче 32 символов — сгенерируйте новый |
| Воркер: `PermissionError` или зависает на Windows | Запускайте с `--pool=solo`: пул по умолчанию (prefork) на Windows не работает |
| Письма не видны | По умолчанию письма печатаются в лог воркера, а не в терминал Django. Проверьте `EMAIL_BACKEND` |
| Письмо пришло не сразу после изменения курса | Это ожидаемо: последняя рассылка была менее 4 часов назад. Письмо уйдёт периодической задачей (проверка каждые 30 минут) |
| Письма не приходят вообще | На курс нет подписчиков, подписчики заблокированы (`is_active=False`), либо задача beat не запущена |
| Beat создаёт файл `celerybeat-schedule` | Это нормально. Файл добавлен в `.gitignore` |
| `W292 no newline at end of file` | В конце файла нет перевода строки. Включите `insert_final_newline` — он уже задан в `.editorconfig` |
| `flake8` ругается на `.venv` и миграции | Параметр `--exclude` в командной строке **заменяет** список из `.flake8`. Запускайте просто `flake8 .` или используйте `--extend-exclude` |
| CI падает на шаге Tests | Проверьте, что сервис `postgres` поднялся (ветка `services` в workflow) и `DB_*` в `env:` совпадают с ним |

---

## 👨‍🌾 Об авторе

Александр **(BUMbiro)** — студент курса **Python-разработки**.
Проект создан в рамках домашних заданий по **Django REST Framework** и **Celery**.

**Стек:** Django · DRF · SimpleJWT · django-filter · drf-spectacular · Stripe · PostgreSQL · Celery · Redis · Pillow

---

## 📝 Лицензия

Учебный проект. Не предназначен для коммерческого использования.
