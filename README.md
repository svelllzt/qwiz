# WoT Team — Interior Design Quiz Platform

> A modern web application for collecting interior design project requests through an interactive multi-step quiz. Built with FastAPI, SQLite, and Telegram bot integration.

---

## 🇬🇧 English Version

### 📋 Overview

**WoT Team** is a full-stack web application designed for interior design studios. It guides potential clients through a visually engaging, multi-step questionnaire (6 steps) to gather project requirements — room type, zones, area, style, budget, and contact details. Upon completion, the submission is saved to the database and admins are notified via Telegram.

### ✨ Features

- **Cyberpunk-themed UI** with glassmorphism, animated backgrounds, and smooth transitions
- **Multi-step quiz** (6 steps) with progress tracking and local storage persistence
- **User authentication** — registration, login, token-based sessions (30-day expiry)
- **Password recovery** via email with time-limited reset tokens
- **Admin panel** — user management, submission review, status updates, notifications
- **Telegram bot** — real-time notifications to admins about new submissions
- **SMTP email** — password reset emails, configurable via admin panel
- **RESTful API** — fully documented with Pydantic validation
- **SQLite database** — zero-configuration, file-based storage

### 🛠 Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.10+, FastAPI, Pydantic |
| **Database** | SQLite 3 |
| **Frontend** | Vanilla HTML/CSS/JS, Font Awesome 6, Google Fonts |
| **Telegram Bot** | aiogram (optional) or raw HTTP polling |
| **Email** | smtplib (SMTP) |
| **Auth** | SHA-256 hashed passwords, Bearer token auth |

### 📁 Project Structure

```
itdon2/
├── backend/
│   ├── main.py          # FastAPI application (server)
│   └── bot.py           # Telegram bot (aiogram or polling)
├── profile/
│   ├── index.html       # Landing page + auth modals
│   ├── profile.html     # User profile page
│   ├── admin.html       # Admin dashboard
│   └── agree.html       # Consent/agreement page
├── questions/
│   ├── 1.html           # Q1: Room type
│   ├── 2.html           # Q2: Zones
│   ├── 3.html           # Q3: Area (sq.m)
│   ├── 4.html           # Q4: Style
│   └── ...              # Q5–Q6: Budget & contact
├── static/              # Images, assets
├── .env                 # Environment variables
└── quiz_submissions.db  # SQLite database (auto-created)
```

### 🚀 Getting Started

#### Prerequisites

- Python 3.10 or higher
- pip package manager

#### Installation

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd itdon2
   ```

2. **Install dependencies:**
   ```bash
   pip install fastapi uvicorn python-dotenv pydantic aiohttp aiogram
   ```

3. **Configure environment (optional):**
   Edit `.env` file with your SMTP and Telegram settings:
   ```env
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=your_email@gmail.com
   SMTP_PASSWORD=your_app_password
   SMTP_FROM_NAME=WoT Team
   SMTP_FROM_EMAIL=your_email@gmail.com
   SMTP_USE_TLS=true
   ```

4. **Start the server:**
   ```bash
   cd backend
   uvicorn main:app --host 0.0.0.0 --port 1488 --reload
   ```

5. **Open in browser:**
   Navigate to `http://localhost:1488`

### 🔐 Default Admin Access

The root admin account is created automatically on first launch:

| Username | Password |
|----------|----------|
| `admin`  | `120609` |

> ⚠️ **Important:** Change the default password immediately after first login!

### 📡 API Endpoints

#### Public
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/register` | Register a new user |
| `POST` | `/api/login` | User login |
| `POST` | `/api/auth/request-password-reset` | Request password reset email |
| `POST` | `/api/auth/reset-password` | Reset password with token |
| `POST` | `/api/submit` | Submit quiz answers |
| `GET`  | `/api/me` | Get current user info |
| `PUT`  | `/api/me/password` | Change password |

#### Admin (requires admin session token)
| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/admin/login` | Admin login |
| `GET`  | `/api/admin/users` | List all users |
| `GET`  | `/api/admin/submissions` | List all submissions |
| `PUT`  | `/api/admin/submissions/{id}/status` | Update submission status |
| `PUT`  | `/api/admin/users/{id}/password` | Change user password |
| `GET/PUT` | `/api/admin/notifications/*` | Notification settings |

### 🤖 Telegram Bot Setup

1. Create a bot via [@BotFather](https://t.me/BotFather) and get the token
2. In the admin panel, go to **Notifications** settings
3. Enter your **Bot Token** and **Admin Chat IDs** (comma-separated)
4. The bot restarts automatically with new settings

The bot supports `/start`, `/help`, and `/status` commands for admins only.

### 📊 Database Schema

- **users** — registered users (id, username, email, password_hash, phone, role, token)
- **submissions** — quiz submissions (id, user_id, room_type, zones, area, style, budget, name, phone, comment, status)
- **password_reset_tokens** — password reset tokens (id, user_id, token, expires_at, used)
- **app_settings** — application settings stored as JSON (notification config)

---

## 🇷🇺 Русская версия

### 📋 Обзор

**WoT Team** — полнофункциональное веб-приложение для студий дизайна интерьера. Оно проводит потенциальных клиентов через визуально привлекательный многошаговый квиз (6 шагов) для сбора требований к проекту — тип помещения, зоны, площадь, стиль, бюджет и контактные данные. После завершения заявка сохраняется в базу данных, а администраторы получают уведомление через Telegram.

### ✨ Возможности

- **UI в стиле киберпанк** с глассморфизмом, анимированным фоном и плавными переходами
- **Многошаговый квиз** (6 шагов) с отслеживанием прогресса и сохранением в localStorage
- **Аутентификация пользователей** — регистрация, вход, токены сессии (срок 30 дней)
- **Восстановление пароля** через email с временными токенами
- **Панель администратора** — управление пользователями, просмотр заявок, обновление статусов, уведомления
- **Telegram-бот** — мгновенные уведомления администраторам о новых заявках
- **SMTP email** — письма для сброса пароля, настройка через панель администратора
- **RESTful API** — полностью документирован с валидацией через Pydantic
- **SQLite** — без конфигурации, файловое хранилище

### 🛠 Технологический стек

| Уровень | Технология |
|---------|-----------|
| **Бэкенд** | Python 3.10+, FastAPI, Pydantic |
| **База данных** | SQLite 3 |
| **Фронтенд** | Vanilla HTML/CSS/JS, Font Awesome 6, Google Fonts |
| **Telegram-бот** | aiogram (опционально) или HTTP polling |
| **Email** | smtplib (SMTP) |
| **Авторизация** | SHA-256 хеширование паролей, Bearer token auth |

### 📁 Структура проекта

```
itdon2/
├── backend/
│   ├── main.py          # FastAPI приложение (сервер)
│   └── bot.py           # Telegram бот (aiogram или polling)
├── profile/
│   ├── index.html       # Лендинг + модальные окна авторизации
│   ├── profile.html     # Страница профиля пользователя
│   ├── admin.html       # Панель администратора
│   └── agree.html       # Страница согласия на обработку данных
├── questions/
│   ├── 1.html           # Q1: Тип помещения
│   ├── 2.html           # Q2: Зоны
│   ├── 3.html           # Q3: Площадь (кв.м)
│   ├── 4.html           # Q4: Стиль
│   └── ...              # Q5–Q6: Бюджет и контакты
├── static/              # Изображения, ассеты
├── .env                 # Переменные окружения
└── quiz_submissions.db  # База данных SQLite (создаётся автоматически)
```

### 🚀 Быстрый старт

#### Требования

- Python 3.10 или выше
- Менеджер пакетов pip

#### Установка

1. **Клонируйте репозиторий:**
   ```bash
   git clone <url-вашего-репозитория>
   cd itdon2
   ```

2. **Установите зависимости:**
   ```bash
   pip install fastapi uvicorn python-dotenv pydantic aiohttp aiogram
   ```

3. **Настройте окружение (опционально):**
   Отредактируйте файл `.env`:
   ```env
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=ваш_email@gmail.com
   SMTP_PASSWORD=пароль_приложения
   SMTP_FROM_NAME=WoT Team
   SMTP_FROM_EMAIL=ваш_email@gmail.com
   SMTP_USE_TLS=true
   ```

4. **Запустите сервер:**
   ```bash
   cd backend
   uvicorn main:app --host 0.0.0.0 --port 1488 --reload
   ```

5. **Откройте в браузере:**
   Перейдите по адресу `http://localhost:1488`

### 🔐 Доступ администратора по умолчанию

Рут-администратор создаётся автоматически при первом запуске:

| Логин | Пароль |
|-------|--------|
| `admin` | `120609` |

> ⚠️ **Важно:** Смените пароль по умолчанию сразу после первого входа!

### 📡 API эндпоинты

#### Публичные
| Метод | Эндпоинт | Описание |
|-------|----------|----------|
| `POST` | `/api/register` | Регистрация нового пользователя |
| `POST` | `/api/login` | Вход пользователя |
| `POST` | `/api/auth/request-password-reset` | Запрос письма для сброса пароля |
| `POST` | `/api/auth/reset-password` | Сброс пароля по токену |
| `POST` | `/api/submit` | Отправка ответов квиза |
| `GET`  | `/api/me` | Информация о текущем пользователе |
| `PUT`  | `/api/me/password` | Смена пароля |

#### Администратора (требует токен сессии администратора)
| Метод | Эндпоинт | Описание |
|-------|----------|----------|
| `POST` | `/api/admin/login` | Вход администратора |
| `GET`  | `/api/admin/users` | Список всех пользователей |
| `GET`  | `/api/admin/submissions` | Список всех заявок |
| `PUT`  | `/api/admin/submissions/{id}/status` | Обновление статуса заявки |
| `PUT`  | `/api/admin/users/{id}/password` | Смена пароля пользователя |
| `GET/PUT` | `/api/admin/notifications/*` | Настройки уведомлений |

### 🤖 Настройка Telegram-бота

1. Создайте бота через [@BotFather](https://t.me/BotFather) и получите токен
2. В панели администратора перейдите в раздел **Уведомления**
3. Введите **токен бота** и **ID чатов администраторов** (через запятую)
4. Бот автоматически перезапустится с новыми настройками

Бот поддерживает команды `/start`, `/help` и `/status` только для администраторов.

### 📊 Схема базы данных

- **users** — зарегистрированные пользователи (id, username, email, password_hash, phone, role, token)
- **submissions** — заявки квиза (id, user_id, room_type, zones, area, style, budget, name, phone, comment, status)
- **password_reset_tokens** — токены сброса пароля (id, user_id, token, expires_at, used)
- **app_settings** — настройки приложения в формате JSON (конфигурация уведомлений)

---

## 📄 License

This project is provided as-is for internal use.

## 🤝 Contributing

For any questions or improvements, contact the development team.
