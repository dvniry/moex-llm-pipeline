# MOEX News Summarizer — LLM Pipeline

Скрипт принимает тикеры MOEX, собирает свежие новости из RSS-лент (РБК, Коммерсантъ, РосИнвест, ТАСС), отправляет их в NVIDIA Nemotron 3 Super через OpenRouter и сохраняет структурированный JSON с саммари, сентиментом и рыночным прогнозом.

## Задача

Задание 2 — API-пайплайн: данные → LLM → результат  
Вариант: саммаризация финансовых новостей MOEX с аналитическими выводами.

## Пайплайн

```
Тикеры (CLI аргументы)
        |
        v
RSS-ленты: РБК, Коммерсантъ, РосИнвест, ТАСС
        |
        v
OpenRouter API  openrouter.ai/api/v1/chat/completions
  model: nvidia/nemotron-3-super-120b-a12b:free
        |
        v
results.json
```

## Структура проекта

```
moex-llm-pipeline/
├── pipeline.py      # основной скрипт
├── tickers.txt      # список тикеров (справочно)
├── results.json     # пример результата работы скрипта
├── requirements.txt # зависимости (только stdlib)
└── README.md
```

## Установка и запуск

### 1. Клонировать репозиторий

```bash
git clone https://github.com/dvniry/moex-llm-pipeline.git
cd moex-llm-pipeline
```

### 2. Python 3.8+ — никаких зависимостей

```bash
python --version  # 3.8 и выше
# pip install не нужен — только стандартная библиотека
```

### 3. Получить OpenRouter API Key

1. Зарегистрироваться на https://openrouter.ai
2. Перейти в Keys -> Create Key
3. Создать файл `.env` в папке проекта:

```
OPENROUTER_API_KEY=sk-or-v1-...
```

### 4. Запуск

Тикеры через CLI:
```bash
python pipeline.py SBER GAZP LKOH YNDX
```

Без аргументов (дефолтный список: SBER GAZP LKOH YNDX GMKN):
```bash
python pipeline.py
```

Результат сохраняется в `results.json`.

## Источники новостей

| Источник | RSS URL |
|----------|---------|
| РБК | rssexport.rbc.ru/rbcnews/news/30/full.rss |
| Коммерсантъ | kommersant.ru/RSS/news.xml |
| РосИнвест | rosinvest.com/rosinvest_com.rss |
| ТАСС | tass.ru/rss/v2.xml |

Новости фильтруются по ключевым словам тикера. Добавить новый тикер:
```python
TICKER_KEYWORDS["AFLT"] = ["аэрофлот", "aeroflot"]
```

## Пример входных данных

```
SBER GAZP LKOH
```

## Пример выходных данных (results.json)

```json
{
  "meta": {
    "pipeline": "RSS -> OpenRouter -> Nemotron 3 Super",
    "model": "nvidia/nemotron-3-super-120b-a12b:free",
    "generated_at": "2026-05-14T10:15:42Z",
    "tickers": ["SBER", "GAZP"],
    "total": 2,
    "ok": 2,
    "errors": 0
  },
  "results": [
    {
      "ticker": "SBER",
      "fetched_news": [
        {
          "title": "Сбербанк нарастил чистую прибыль на 21% за четыре месяца",
          "body": "По итогам января-апреля чистая прибыль составила...",
          "date": "Wed, 13 May",
          "link": "https://rbc.ru/..."
        }
      ],
      "analysis": {
        "ticker": "SBER",
        "company_name": "ПАО Сбербанк",
        "news_count": 2,
        "summaries": [
          {
            "headline": "Сбербанк нарастил прибыль на 21%",
            "summary": "Чистая прибыль за 4 месяца выросла на 21% на фоне роста процентных доходов.",
            "sentiment": "positive",
            "date": "2026-05-13"
          }
        ],
        "overall_sentiment": "positive",
        "key_themes": ["прибыль", "процентные доходы"],
        "market_outlook": {
          "direction": "up",
          "confidence": "high",
          "expected_change_pct": 2.5,
          "reasoning": "Сильные финансовые результаты поддерживают котировки.",
          "risks": ["снижение ключевой ставки ЦБ", "рост резервов"]
        },
        "recommendation": "buy",
        "recommendation_reason": "Устойчивый рост прибыли и дивидендная привлекательность."
      },
      "status": "ok",
      "processed_at": "2026-05-14T10:15:44Z"
    }
  ]
}
```

## Поля ответа модели

| Поле | Тип | Описание |
|------|-----|----------|
| `summaries[].summary` | string | Краткое содержание новости (1-2 предл.) |
| `summaries[].sentiment` | positive/negative/neutral | Тональность новости |
| `overall_sentiment` | positive/negative/neutral | Общий сентимент по тикеру |
| `key_themes` | string[] | Ключевые темы новостного потока |
| `market_outlook.direction` | up/down/sideways | Прогнозируемое направление |
| `market_outlook.expected_change_pct` | float/null | Ожидаемое изменение цены, % |
| `market_outlook.reasoning` | string | Обоснование прогноза |
| `market_outlook.risks` | string[] | Ключевые риски |
| `recommendation` | buy/hold/sell/watch | Торговая рекомендация |

## Модель

NVIDIA Nemotron 3 Super 120B — гибридная MoE архитектура Mamba-Transformer,
120B параметров (активных 12B), контекст 128k токенов.
Доступна бесплатно через OpenRouter: https://openrouter.ai/nvidia/nemotron-3-super-120b-a12b:free

## Автор

dvniry  
Задание 2 «API-пайплайн: данные → LLM → результат»
