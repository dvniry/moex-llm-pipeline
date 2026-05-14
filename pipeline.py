"""
MOEX News Summarizer Pipeline
Tickers -> RSS (РБК, Коммерсантъ, РосИнвест, ТАСС) -> OpenRouter -> Nemotron 3 Super -> JSON
"""

import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


def _load_env(path=".env"):
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key   = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except FileNotFoundError:
        pass

_load_env()


OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL              = "nvidia/nemotron-3-super-120b-a12b:free"
BASE_URL           = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_TICKERS    = ["SBER", "GAZP", "LKOH", "YNDX", "GMKN"]
NEWS_PER_TICKER    = 5
OUTPUT_FILE        = "results.json"
MAX_BODY_CHARS     = 300

if not OPENROUTER_API_KEY:
    print("ERROR: OPENROUTER_API_KEY not found. Add to .env: OPENROUTER_API_KEY=sk-or-v1-...")
    sys.exit(1)

print(f"Key loaded: {OPENROUTER_API_KEY[:12]}...")


TICKER_KEYWORDS = {
    "SBER":  ["сбербанк", "сбер", "sber"],
    "GAZP":  ["газпром", "gazprom"],
    "LKOH":  ["лукойл", "lukoil"],
    "YNDX":  ["яндекс", "yandex"],
    "GMKN":  ["норникель", "норильский никель", "norilsk"],
    "NVTK":  ["новатэк", "novatek"],
    "ROSN":  ["роснефть", "rosneft"],
    "MGNT":  ["магнит", "magnit"],
    "MTSS":  ["мтс"],
    "ALRS":  ["алроса", "alrosa"],
    "AFLT":  ["аэрофлот", "aeroflot"],
    "POLY":  ["полюс", "polyus"],
}

RSS_FEEDS = [
    "https://rssexport.rbc.ru/rbcnews/news/30/full.rss",
    "https://www.kommersant.ru/RSS/news.xml",
    "https://rosinvest.com/rosinvest_com.rss",
    "https://tass.ru/rss/v2.xml",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text).strip()


def fetch_rss(url: str) -> list:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
    except Exception as e:
        print(f"  RSS unavailable {url.split('/')[2]}: {e}")
        return []

    result = []
    for item in root.findall(".//item"):
        def g(tag):
            el = item.find(tag)
            return (el.text or "").strip() if el is not None else ""

        title = strip_html(g("title"))
        body  = strip_html(g("description") or g("summary"))[:MAX_BODY_CHARS]
        date  = (g("pubDate") or g("published") or "")[:16]
        link  = g("link")
        if title:
            result.append({"title": title, "body": body, "date": date, "link": link})
    return result


def fetch_news_for_ticker(ticker: str, limit: int = 5) -> list:
    keywords = TICKER_KEYWORDS.get(ticker.upper(), [ticker.lower()])
    found = []

    for feed_url in RSS_FEEDS:
        if len(found) >= limit:
            break
        for art in fetch_rss(feed_url):
            if any(kw in (art["title"] + " " + art["body"]).lower() for kw in keywords):
                art["id"] = str(len(found) + 1)
                found.append(art)
                if len(found) >= limit:
                    break

    if not found:
        found = [{
            "id":    "fallback",
            "title": f"No recent news for {ticker}",
            "body":  f"Analyze {ticker} based on general knowledge about the company.",
            "date":  datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "link":  ""
        }]

    return found[:limit]


SYSTEM_PROMPT = """Ты финансовый аналитик рынка MOEX. Получаешь новости по тикеру.
Верни ТОЛЬКО валидный JSON без markdown и пояснений:
{
  "ticker": "",
  "company_name": "",
  "news_count": 0,
  "summaries": [{"headline": "", "summary": "", "sentiment": "positive|negative|neutral", "date": ""}],
  "overall_sentiment": "positive|negative|neutral",
  "key_themes": [],
  "market_outlook": {
    "direction": "up|down|sideways",
    "confidence": "high|medium|low",
    "expected_change_pct": null,
    "reasoning": "",
    "risks": []
  },
  "recommendation": "buy|hold|sell|watch",
  "recommendation_reason": ""
}"""


def call_nemotron(ticker: str, news: list) -> dict:
    def build_payload(news_items):
        news_text = "\n\n".join(
            f"[{i+1}] {n['date']} | {n['title']}\n{n['body']}"
            for i, n in enumerate(news_items)
        )
        return json.dumps({
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": f"Ticker: {ticker}\nNews count: {len(news_items)}\n\n{news_text}"}
            ],
            "temperature":     0.1,
            "max_tokens":      2048,
            "response_format": {"type": "json_object"}
        }).encode("utf-8")

    headers = {
        "Content-Type":  "application/json",
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer":  "https://github.com/moex-llm-pipeline",
        "X-Title":       "MOEX News Summarizer"
    }

    current_news = news[:]
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(
                BASE_URL, data=build_payload(current_news),
                headers=headers, method="POST"
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw     = json.loads(resp.read().decode("utf-8"))
                content = raw["choices"][0]["message"]["content"].strip()
                if content.startswith("```"):
                    content = content.split("```")[1]
                    if content.startswith("json"):
                        content = content[4:]
                return json.loads(content.strip())
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="ignore")
            if e.code in (429, 503) and attempt < 3:
                print(f"  Rate limit, waiting 15s (attempt {attempt})...")
                time.sleep(15)
            else:
                raise RuntimeError(f"HTTP {e.code}: {err[:200]}")
        except json.JSONDecodeError:
            if attempt < 3:
                print(f"  JSON truncated, retrying with titles only (attempt {attempt})...")
                for n in current_news:
                    n["body"] = ""
            else:
                raise RuntimeError("Invalid JSON after 3 attempts")

    raise RuntimeError("Max retries exceeded")


def main():
    tickers = [t.upper().strip() for t in (sys.argv[1:] or DEFAULT_TICKERS)]

    print(f"Tickers : {', '.join(tickers)}")
    print(f"Model   : {MODEL}")
    print(f"Output  : {OUTPUT_FILE}")
    print()

    results, errors = [], []

    for i, ticker in enumerate(tickers, 1):
        print(f"[{i}/{len(tickers)}] {ticker}")

        news = fetch_news_for_ticker(ticker, limit=NEWS_PER_TICKER)
        print(f"  news: {len(news)} | fallback: {news[0]['id'] == 'fallback'}")

        try:
            analysis = call_nemotron(ticker, news)
            status   = "ok"
            outlook  = analysis.get("market_outlook", {})
            change   = outlook.get("expected_change_pct")
            change_s = f"{change:+.1f}%" if isinstance(change, (int, float)) else "n/a"
            print(f"  sentiment: {analysis.get('overall_sentiment','?')} | "
                  f"direction: {outlook.get('direction','?')} ({change_s}) | "
                  f"rec: {analysis.get('recommendation','?')}")
        except Exception as e:
            print(f"  error: {e}")
            analysis = {}
            status   = f"error: {e}"
            errors.append({"ticker": ticker, "error": str(e)})

        results.append({
            "ticker":       ticker,
            "fetched_news": news,
            "analysis":     analysis,
            "status":       status,
            "processed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        })

        if i < len(tickers):
            time.sleep(1)

    output = {
        "meta": {
            "pipeline":     "RSS -> OpenRouter -> Nemotron 3 Super",
            "model":        MODEL,
            "sources":      RSS_FEEDS,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tickers":      tickers,
            "total":        len(results),
            "ok":           sum(1 for r in results if r["status"] == "ok"),
            "errors":       len(errors)
        },
        "results": results
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\nDone. {OUTPUT_FILE} | ok: {output['meta']['ok']}/{len(results)}")
    if errors:
        print(f"Errors: {[e['ticker'] for e in errors]}")


if __name__ == "__main__":
    main()