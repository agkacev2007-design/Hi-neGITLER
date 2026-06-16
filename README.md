# BSH Research Bot — Telegram-бот о British Shorthair

Telegram-бот ищет **реальные научные публикации** о британской короткошёрстной кошке (British Shorthair) в PubMed, Crossref, Google Scholar и ResearchGate. Бот не выдумывает статьи и честно помечает косвенные доказательства.

## Возможности

| Команда | Описание |
|---------|----------|
| `/start` | Приветствие и краткая инструкция |
| `/help` | Список команд |
| `/articles [тема]` | Поиск статей по теме или последние 5 из кэша |
| `/random` | Случайная статья из базы |
| `/top` | Топ-3 по метрике убедительности |

**Темы:** `здоровье`, `характер`, `интеллект`, `внешность`, `уход` (или `health`, `character`, …)

## Установка

### 1. Быстрый запуск на Windows (рекомендуется)

Дважды щёлкните по файлам в папке проекта:

1. **`install.bat`** — создаёт venv и ставит зависимости (без PowerShell activate)
2. **`run.bat`** — запускает бота (спросит токен, если не задан)

### 2. Ручная установка

```bash
cd "телег бот"
python -m venv venv
```

**Windows — без `activate` (обход ошибки ExecutionPolicy):**

```cmd
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe bot.py
```

**Windows PowerShell** — если нужен `activate`, один раз выполните:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

**Linux / macOS:**

```bash
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Если pip не может скачать с pypi.org

Ошибка `ReadTimeoutError` / `Connection reset` — используйте зеркало:

```cmd
venv\Scripts\python.exe -m pip install -r requirements.txt --default-timeout=300 -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
```

Или просто запустите **`install.bat`** — он уже настроен на зеркало.

### 4. Токен бота

1. Создайте бота через [@BotFather](https://t.me/BotFather) в Telegram.
2. Скопируйте токен и задайте переменную окружения:

**Windows (PowerShell):**
```powershell
$env:TELEGRAM_BOT_TOKEN = "ВАШ_ТОКЕН"
```

**Windows (cmd):**
```cmd
set TELEGRAM_BOT_TOKEN=ВАШ_ТОКЕН
```

**Linux / macOS:**
```bash
export TELEGRAM_BOT_TOKEN="ВАШ_ТОКЕН"
```

### 5. Запуск

```bash
python bot.py
```

## Структура проекта

```
телег бот/
├── bot.py              # Точка входа, обработчики команд
├── config.py           # Конфигурация и поисковые запросы
├── database.py         # SQLite-кэш (24 ч)
├── scoring.py          # Метрика убедительности 1–10
├── translator.py       # Перевод аннотаций на русский
├── formatters.py       # Форматирование для Telegram
├── search/
│   ├── aggregator.py   # Объединение источников
│   ├── pubmed.py       # PubMed E-utilities API
│   ├── crossref.py   # Crossref API + верификация DOI
│   ├── scholar.py      # Google Scholar (парсинг)
│   └── researchgate.py # ResearchGate (парсинг)
├── requirements.txt
└── README.md
```

## Внутренние поисковые запросы

Бот автоматически формирует запросы на русском и английском.

### Базовые (всегда)

- `British Shorthair cat advantages`
- `British Shorthair health benefits`
- `British Shorthair temperament study`
- `британская короткошёрстная лучшая порода исследование`
- `научное обоснование преимущества британской кошки`

### По темам

| Тема | Примеры запросов |
|------|------------------|
| **здоровье** | `British Shorthair genetic health`, `British Shorthair HCM prevalence`, `британская короткошёрстная здоровье генетика` |
| **характер** | `British Shorthair temperament personality`, `British Shorthair calm friendly`, `британская короткошёрстная характер темперамент` |
| **интеллект** | `British Shorthair cognition intelligence`, `cat breed problem solving British Shorthair` |
| **внешность** | `British Shorthair breed standard morphology`, `британская короткошёрстная стандарт породы` |
| **уход** | `British Shorthair grooming low maintenance`, `британская короткошёрстная уход содержание` |

## Метрика убедительности (1–10)

Оценка складывается из:

- типа источника (PubMed > Crossref > Scholar > ResearchGate);
- наличия DOI;
- года публикации;
- числа цитирований (если доступно);
- прямого упоминания British Shorthair в тексте.

## Научная этика

- Бот **не генерирует** вымышленные публикации.
- Если статья не утверждает напрямую «лучшесть» породы, это помечается как **косвенное доказательство**.
- При недостатке прямых данных бот интерпретирует исследования по критериям (здоровье, характер, уход и т.д.) с явным предупреждением.

## Ограничения

- Google Scholar и ResearchGate могут блокировать частые запросы (429/403).
- Не все статьи содержат полную аннотацию в бесплатных API.
- Перевод аннотаций использует Google Translate (через `deep-translator`) и может быть неточным.

## Примеры использования

```
/articles здоровье
/articles характер
/articles
/random
/top
```
