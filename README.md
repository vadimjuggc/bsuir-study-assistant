<div align="center">

# 🎓 BSUIR Study Assistant Bot

**Личный Telegram-ассистент студента БГУИР для контроля учёбы, пропусков, дедлайнов и сессии.**  
Работает 24/7 в облаке, подключается к официальному API ИИС БГУИР и не требует сторонних библиотек.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(stdlib)-2EA44F?style=for-the-badge)](#)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white)](./Dockerfile)
[![Render](https://img.shields.io/badge/Hosted%20on-Render%20Free-46E3B7?style=for-the-badge&logo=render&logoColor=black)](https://render.com/)
[![BSUIR IIS API](https://img.shields.io/badge/API-IIS%20BSUIR%20v1-FF6B00?style=for-the-badge)](https://iis.bsuir.by/api)

</div>

---

## ✨ Что умеет ассистент

| Модуль | Описание |
| :--- | :--- |
| **📊 Умная сводка дня** | Присылает утренний (`08:00`) и вечерний (`20:00`) дайджест: бюджет пропусков, ближайшие дедлайны и на какие пары завтра особенно важно прийти. |
| **⚠️ Контроль пропусков (10 ч/мес)** | Считает учитываемые неуважительные пропуски **помесячно** (исключая ФизК и кураторский час) и показывает, сколько пар ещё можно пропустить в текущем месяце. |
| **🔥 Дедлайны и прогресс-бары** | Визуализирует прогресс по лабораторным и курсовому проекту, равномерно распределяет рекомендуемые дедлайны до зачётной недели. |
| **✅ Отметка в один тап** | Интерактивные inline-кнопки в Telegram для отметки сданных лабораторных и прогресса курсового. |
| **📢 Объявления преподавателей** | Автоматически опрашивает API ИИС по всем преподавателям группы и собирает их актуальные объявления. |
| **🎓 Сессия и симулятор балла** | Обратный отсчёт до каждого экзамена + расчёт, на какой средний балл нужно сдать сессию для выхода на `8.5` / `8.7` / `9.0`. |
| **📅 Экспорт в календарь (`.ics`)** | Генерация iCalendar-файла с парами на 14 дней вперёд (с учётом подгруппы и номера учебной недели) и датами экзаменов. |

---

## 🏗 Архитектура

```mermaid
flowchart LR
    IIS["🌐 API ИИС БГУИР<br/>(iis.bsuir.by/api/v1)"] -->|Расписание, неделя, объявления| Client["iis_client.py"]
    State["📦 student_state.json<br/>(Оценки, лабы, пропуски)"] --> Analyzer["analyzer.py / tg_views.py"]
    Client --> Analyzer
    Analyzer --> Bot["🤖 tg_bot.py<br/>(Long-polling + 08:00/20:00)"]
    Bot <-->|HTML-карточки и кнопки| TG["📱 Telegram"]
    GH["⏱ GitHub Actions<br/>(ping каждые 10 мин)"] -->|Keep-alive HTTP :8080| Bot
```

---

## 📂 Структура проекта

```text
├── .github/workflows/
│   └── keep_alive.yml      # Пинг Render каждые 10 минут (24/7 без засыпания)
├── data/
│   └── student_state.json  # Состояние успеваемости, лаб, пропусков и экзаменов
├── src/
│   ├── config.py           # Загрузка .env и настроек группы/подгруппы
│   ├── iis_client.py       # Клиент публичного API ИИС БГУИР + diff расписания
│   ├── analyzer.py         # Аналитика пропусков, дедлайны, отчёты
│   ├── calendar_export.py  # Генератор .ics календаря
│   ├── lab_scaffold.py     # Создание папок и шаблонов под лабораторные
│   ├── notify.py           # Отправка уведомлений в Telegram
│   ├── tg_views.py         # HTML-карточки и интерактивные кнопки бота
│   └── tg_bot.py           # Telegram-бот + планировщик + HTTP healthcheck
├── Dockerfile              # Образ для облачного деплоя (Python 3.12-slim)
├── Procfile                # Точка входа для PaaS
├── run_daily.py            # CLI-запуск ежедневного отчёта и экспорта .ics
└── start_bot.vbs           # Тихий фоновый запуск на Windows (без консоли)
```

---

## 🚀 Быстрый старт

### 1. Локальный запуск (без установки зависимостей)
```bash
git clone https://github.com/vadimjuggc/bsuir-study-assistant.git
cd bsuir-study-assistant

cp .env.example .env
# Укажи в .env: IIS_GROUP, IIS_SUBGROUP и TELEGRAM_BOT_TOKEN

python src/tg_bot.py
```

### 2. Деплой 24/7 в облако (Render / Docker)
1. Форкни репозиторий и подключи его как **Web Service** (Runtime: `Docker`, Plan: `Free`).
2. Добавь переменные окружения:
   - `IIS_GROUP` — номер группы (например, `513801`)
   - `IIS_SUBGROUP` — номер подгруппы (`0`, `1` или `2`)
   - `TELEGRAM_BOT_TOKEN` — токен от `@BotFather`
   - `PORT` — `8080`
3. Включи workflow [keep_alive.yml](./.github/workflows/keep_alive.yml), указав URL своего сервиса, чтобы бесплатный контейнер не засыпал.

---

<div align="center">
<sub>Сделано на чистом Python (standard library) для автоматизации учёбы в БГУИР.</sub>
</div>
