# ML-модуль «РевмаПуть» (Спринт 5 + Вторая волна)

Генеративный модуль для портала раннего выявления ревматологических заболеваний:
- пересказ результата скрининговой анкеты человеческим языком и генерация «списка вопросов к врачу» через **GigaChat API** (`GIGACHAT_API_PERS`);
- программный пост-валидатор (`guardrails.py`) против диагностических формулировок, назначений препаратов и утечек PII;
- контроль задержки, расхода токенов, расчётной стоимости и дневных лимитов (`metrics.py`);
- готовый FastAPI-роутер (`router.py`) для подключения к бэкенду команды;
- пакетный прогон **50 синтетических кейсов** (`batch_eval.py`) и протокол для рецензии курирующего врача;
- **вторая волна:** персонализированные пояснения по дневнику симптомов (`symptom_entries`) для личного кабинета.

## Структура

```text
ml/
├── config.py                     # Конфигурация GigaChat и лимитов из env
├── gigachat_client.py            # OAuth2-кэш, Semaphore(1), retry, SSL/CA
├── metrics.py                    # Латентность (avg/p95), токены, стоимость, бюджет
├── guardrails.py                 # Пост-валидация (диагнозы, лекарства, RF, PII)
├── generator.py                  # Генерация пояснений скрининга + дневника + фолбэк
├── schemas.py                    # Pydantic-схемы (совместимы с ResultOut и symptom_entries)
├── router.py                     # FastAPI APIRouter (/api/v1/ml/*)
├── batch_eval.py                 # CLI-прогон 50 кейсов -> CSV + Markdown протокол
├── prompts/
│   ├── system_prompt.md          # Промпт скрининга (v1.0)
│   └── diary_prompt.md           # Промпт дневника симптомов (вторая волна)
├── synthetic_cases_50.json       # 50 синтетических кейсов для Спринта 5
├── diary_mock_cases.json         # 5 кейсов дневника симптомов
├── mock_cases.json               # 5 базовых кейсов (совместимость со Спринтом 1)
├── protocol/
│   ├── manual_review_protocol.md # Протокол ручной проверки + лист согласования врача
│   └── manual_review_50.csv      # Таблица 50 кейсов для Google Sheets / Excel
└── tests/
    ├── test_ml_guardrails.py
    ├── test_gigachat_client.py
    └── test_ml_pipeline.py
```

## Быстрый старт с GigaChat API

1. Скопируйте каталог `ml/` в корень `revmaput-common` (рядом с `app/` и `analyst/`).
2. Задайте переменные окружения (на основе `.env.example`, не коммитьте ключи в git):

```bash
export GIGACHAT_AUTH_KEY="<ваш Base64 Authorization Key>"
export GIGACHAT_CLIENT_ID="<ваш Client ID>"
export GIGACHAT_SCOPE="GIGACHAT_API_PERS"
export GIGACHAT_MODEL="GigaChat-2-Pro"
# Если на сервере не установлен Russian Trusted Root CA:
# export GIGACHAT_CA_BUNDLE="/path/to/russian_trusted_root_ca.cer"
# или временно для локальной проверки:
# export GIGACHAT_VERIFY_SSL="false"
```

3. Подключите роутер в `app/main.py` бэкенда:

```python
from ml.router import router as ml_router

app.include_router(ml_router)
```

Доступные эндпоинты:
- `POST /api/v1/ml/explain` — пояснение результата скрининга и вопросы к врачу;
- `POST /api/v1/ml/diary-explain` — сводка дневника симптомов для личного кабинета (вторая волна);
- `GET /api/v1/ml/metrics` — статистика задержек, токенов, блокировок guardrails и бюджета;
- `GET /api/v1/ml/health` — статус конфигурации GigaChat.

## Прогон 50 синтетических кейсов и тесты

Запустить все unit- и интеграционные тесты (работают офлайн в CI без ключей):

```bash
python -m unittest discover -s ml/tests -t . -v
```

Прогнать 50 синтетических кейсов на живом GigaChat API и обновить протокол для врача:

```bash
python -m ml.batch_eval --live --delay 0.4
```

Офлайн-прогон (проверка пайплайна на шаблонном фолбэке):

```bash
python -m ml.batch_eval --offline
```
