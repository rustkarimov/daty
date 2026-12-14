ДАТЫ

Сервис для самозанятых мастеров: онлайн-запись клиентов, управление расписанием, статистика.

СТЕК

Backend: Django 4.2, Python 3.11+
Frontend: Django Templates + React (Vite), Bootstrap 5
БД: SQLite (dev) / PostgreSQL (prod)
Шифрование: Fernet (cryptography)
SMS: SMS.ru
Push: pywebpush (VAPID)

УСТАНОВКА (ЛОКАЛЬНО)

Требования:
Python 3.11+
Node.js 18+
Git

Шаги:
1. Клонировать репозиторий:
   git clone <url-репозитория>
   cd mymaster

2. Создать и активировать виртуальное окружение:
   python -m venv venv
   venv\Scripts\activate   # Windows
   source venv/bin/activate # Linux/Mac

3. Установить зависимости:
   pip install -r requirements.txt

4. Создать .env на основе .env.example и заполнить значения.

5. Применить миграции:
   python manage.py migrate

6. Создать суперпользователя:
   python manage.py createsuperuser

7. Собрать фронтенд:
   cd frontend
   npm install
   npm run build
   cd ..

8. Запустить сервер:
   python manage.py runserver

ЗАПУСК ТЕСТОВ

python manage.py test

АРХИТЕКТУРА

РЕЖИМЫ РАБОТЫ: HOME / AWAY

У мастера есть глобальный флаг Master.uses_away_mode — «умеет ли мастер выезжать».
У каждого дня (в Schedule, ExtraWorkingDay, DayOff) есть флаг is_away_day — «выездной ли это день».

Правило: день считается выездным, только если Master.uses_away_mode = True И is_away_day = True у этого дня.
Единый источник правды — ScheduleCalculator.is_away_for_date(target_date). Все места (генерация слотов, создание записи, day-status) должны использовать его.

РАСПИСАНИЕ

Единое расписание без разделения на home/away:
Schedule — регулярное расписание по дням недели (day_of_week, start_time, end_time, is_away_day).
Break — перерывы в регулярном расписании.
ExtraWorkingDay — дополнительный рабочий день на конкретную дату (date, start_time, end_time, is_away_day).
ExtraWorkingDayBreak — перерывы в доп. дне.
DayOff — выходной день на конкретную дату (date, is_away_day).
Vacation — отпуск (диапазон дат start_date–end_date).

Приоритет при определении режима дня:
1. Vacation — день нерабочий (возвращает None).
2. DayOff — день нерабочий.
3. ExtraWorkingDay — рабочий день с указанными часами.
4. Schedule — рабочий день по дню недели.
5. Иначе — нерабочий.

ЗАПИСИ (BOOKING)

Модель Booking — единая для home и away.
Поля, связанные с выездом:
service_mode — 'home' или 'away'.
status — 'pending' (ожидает подтверждения мастером), 'confirmed', 'cancelled', 'completed'.
client_address — адрес клиента (для away).
travel_time_before, travel_time_after — время на дорогу до/после клиента (мин).
duration_extra_minutes — дополнительные минуты к услуге.
buffer_before_minutes, buffer_after_minutes — буферы (для home).

Правила:
Запись от клиента в away-день создаётся со статусом pending (мастер должен подтвердить).
Запись от клиента в home-день создаётся со статусом confirmed.
Запись от мастера (created_by='master') всегда confirmed.

РАСЧЁТ СЛОТОВ

ScheduleCalculator (masters/utils/schedule_utils.py) — ядро логики.
Основные методы:
get_working_hours_and_mode_for_date(date) — возвращает (start, end, is_away_day) или None.
is_away_for_date(date) — единый источник правды (см. выше).
generate_time_slots(date, duration, ...) — генерирует свободные слоты с учётом перерывов, занятых записей, буферов, дороги, лид-тайма.
get_available_dates(days_ahead, min_duration) — список дат, где есть хотя бы один слот.

ШИФРОВАНИЕ ТЕЛЕФОНОВ

Телефоны клиентов хранятся в Booking.encrypted_phone (Fernet).
Для быстрого поиска записей клиента используется Booking.phone_hash — HMAC-SHA256 от нормализованного телефона с ключом мастера (Master.encryption_key). Одинаковый телефон у одного мастера → одинаковый хеш. У разных мастеров — разные хеши.
Утилиты: masters/utils/crypto_utils.py (encrypt_phone, decrypt_phone, compute_phone_hash).

ЧЁРНЫЙ СПИСОК

BlacklistedClient — телефон + мастер. Клиент из ЧС не может записаться. При добавлении в ЧС будущие записи клиента отменяются и переносятся в CancelledBooking (история).

УВЕДОМЛЕНИЯ

Notification — уведомления мастера (новая запись, отмена, изменение, заявка, системные).
При создании записи клиентом создаётся уведомление и отправляется push (если мастер подписан).

PUSH-УВЕДОМЛЕНИЯ

PushSubscription — подписки мастера. Отправка через masters/utils/push_utils.py (send_push_to_master). VAPID-ключ хранится в secrets/vapid_private.pem.

АУТЕНТИФИКАЦИЯ

Мастер: телефон + пароль (CustomUser, USERNAME_FIELD = 'phone').
Клиент: авторизация по звонку (SMS.ru callcheck) — ClientSession, request_call_verification, check_call_status.

СТРУКТУРА ПРОЕКТА

mymaster/
  mymaster/                  # Настройки Django
    settings.py
    urls.py
    ...
  masters/                   # Основное приложение
    models.py                # Master, Service, Schedule, Booking, ...
    views/                   # Views (разбиты по модулям)
      dashboard.py           # Календарь, ближайшие записи, детали
      bookings.py            # Ручное добавление/редактирование
      public.py              # Публичные API (даты, слоты, создание записи)
      schedule.py            # Расписание, доп. дни, выходные, отпуска
      services.py            # Услуги и категории
      profile.py             # Профиль, аватар
      auth.py                # Вход, регистрация, восстановление пароля
      client_api.py          # API для клиентов (по токену)
      clients.py             # Статистика клиентов, ЧС
      notifications.py       # Уведомления
      support.py             # Чат поддержки
      ...
    utils/                   # Утилиты
      schedule_utils.py      # ScheduleCalculator
      crypto_utils.py        # Шифрование, хеш
      sms_utils.py           # SMS.ru
      call_utils.py          # Звонки (SMS.ru)
      push_utils.py          # Push
      rate_limit.py          # Rate limit
      response_utils.py      # api_success / api_error
    templates/               # HTML-шаблоны
    tests/                   # Тесты
    ...
  frontend/                  # React-приложение (Vite)
    src/
      components/            # Dashboard, Services, Schedule, Clients, Profile, Public
      api/                   # API-клиенты
      hooks/                 # useModal, useBodyLock
      utils/                 # api.js, csrf.js, date.js, phoneMask.js
      entries/               # app.jsx, public_app.jsx
    package.json
    vite.config.js
  static/                    # Статика
  media/                     # Загруженные файлы
  requirements.txt
  .env.example
  manage.py

ОСНОВНЫЕ API ENDPOINTS

Публичные (для клиентов):
GET /api/master/<slug>/categories/ — услуги мастера.
GET /api/<slug>/dates/?total_duration=60 — доступные даты.
GET /api/<slug>/slots/?total_duration=60&date=YYYY-MM-DD — доступные слоты.
POST /api/<slug>/book/ — создать запись (одна услуга).
POST /api/<slug>/book-multiple/ — создать запись (несколько услуг).

Приватные (для мастера, требуется авторизация):
GET /api/bookings/ — список ближайших записей (пагинация).
POST /api/booking/<id>/delete/ — удалить запись.
POST /api/booking/<id>/confirm/ — подтвердить запись.
POST /api/booking/<id>/unconfirm/ — снять подтверждение.
GET /api/booking/<id>/details/ — детали записи.
GET /api/clients-statistics/ — статистика клиентов.
POST /api/services/add/ — добавить услугу.
GET /api/schedule/calendar/ — расписание для календаря.
GET /api/day-status/?date=YYYY-MM-DD — статус дня.
POST /api/away-travel/update/ — время на дорогу (away).
POST /api/settings/general/ — общие настройки (uses_away_mode, лид-тайм, буфер).

Аутентификация:
POST /api/mobile/login/ — вход.
POST /api/mobile/register/ — регистрация.
POST /api/mobile/verify/ — подтверждение кода.

Push-уведомления:
GET /api/push/vapid-key/ — публичный VAPID-ключ.
POST /api/push/subscribe/ — подписка.
POST /api/push/unsubscribe/ — отписка.
POST /api/push/check/ — проверка подписки.

Клиент (по токену):
GET /<identifier>/api/booking/<token>/get/ — данные записи.
POST /<identifier>/api/booking/<token>/update/ — перенести запись.
POST /<identifier>/api/booking/<token>/cancel/ — отменить запись.

БЕЗОПАСНОСТЬ

Шифрование телефонов — Fernet (AES-128).
phone_hash — HMAC-SHA256 для поиска.
CSRF-защита — Django встроенная.
XSS-защита — экранирование в шаблонах и JS.
SQL-инъекции — Django ORM.
Пароли — bcrypt (Django default).
Rate limit — SMS, звонки (django.core.cache).

ТЕСТЫ

python manage.py test

Покрытие:
test_schedule.py — ScheduleCalculator (home, away, отпуск, лид-тайм).
test_booking.py — создание записи, шифрование, ЧС, мультизапись.
test_booking_details.py — детали записи, статистика клиента.
test_cancellation.py — удаление записи.
test_logic.py — уведомления, ЧС, мультизапись, рабочие часы.
test_registration.py — регистрация мастера.
test_reminders.py — команда send_pending_reminders.

КАК ВНЕСТИ ВКЛАД

1. Создайте ветку: git checkout -b feature/название.
2. Внесите изменения.
3. Запустите тесты: python manage.py test.
4. Соберите фронт: cd frontend && npm run build.
5. Коммит: git commit -m "Описание".
6. Push: git push origin feature/название.
7. Создайте Pull Request.