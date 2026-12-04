"""
Market news alert bot (free version).

Every run (GitHub Actions, every 30 min):
  1. Reads the news feeds in config.py
  2. Scores each new item with the keyword rules
  3. Sends high-scoring items to Telegram
  4. Logs a PAPER trade for each alert and, on later runs, fills in what the
     price actually did 1 hour and 1 day after the news was published
  5. Once a day (08:00 HKT) sends a digest plus the paper-trading scorecard

No real money and no wallet. Secrets come from environment variables only:
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
"""
import csv
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests

import config

DATA = Path(__file__).parent / "data"
SEEN_FILE = DATA / "seen.json"
STATE_FILE = DATA / "state.json"
LOG_FILE = DATA / "paper_log.csv"
LOG_FIELDS = ["alert_id", "published_utc", "source", "topic", "title", "asset", "direction",
              "entry_time", "entry_price", "ret_1h", "ret_1d", "status"]
HKT = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (newsbot; personal research)"}


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------
def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def read_log():
    if not LOG_FILE.exists():
        return []
    with LOG_FILE.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_log(rows):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
def send_telegram(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[telegram disabled] would send:\n" + text + "\n")
        return
    # Telegram limit is 4096 characters per message
    for i in range(0, len(text), 3900):
        chunk = text[i:i + 3900]
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              data={"chat_id": chat_id, "text": chunk, "parse_mode": "HTML",
                                    "disable_web_page_preview": "true"}, timeout=20)
            if not r.ok:
                print("Telegram error:", r.status_code, r.text[:200])
        except requests.RequestException as e:
            print("Telegram request failed:", e)
        time.sleep(1)


# ---------------------------------------------------------------------------
# News
# ---------------------------------------------------------------------------
def fetch_feed(feed):
    # Google News rate-limits rapid requests (HTTP 429): pause between feeds,
    # and if blocked, wait and try once more.
    if "news.google.com" in feed["url"]:
        time.sleep(4)
    for attempt in (1, 2):
        try:
            r = requests.get(feed["url"], headers=UA, timeout=20)
            if r.status_code == 429 and attempt == 1:
                time.sleep(20)
                continue
            r.raise_for_status()
            return feedparser.parse(r.content).entries
        except Exception as e:  # one broken feed must not stop the bot
            if attempt == 2:
                print(f"Feed failed: {feed['name']}: {e}")
    return []


def entry_time(e):
    t = e.get("published_parsed") or e.get("updated_parsed")
    if t:
        return datetime(*t[:6], tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def norm_title(title):
    """Same story from 5 outlets -> one key. Google News appends ' - Publisher'."""
    t = re.sub(r"\s+-\s+[^-]+$", "", title.lower())
    return re.sub(r"[^\w]+", "", t)[:70]


def score_item(text, source_weight):
    matched, assets, directions = [], [], set()
    score = source_weight
    for rule in config.RULES:
        if any(re.search(p, text, re.IGNORECASE) for p in rule["patterns"]):
            matched.append(rule["topic"])
            score += rule["weight"]
            for a in rule["assets"]:
                if a not in assets:
                    assets.append(a)
            if rule["direction"]:
                directions.add(rule["direction"])
    if not matched:
        return 0, [], [], 0
    direction = directions.pop() if len(directions) == 1 else 0  # conflicting signals -> 0
    return score, matched, assets, direction


def collect_new_items(seen):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=config.MAX_ITEM_AGE_HOURS)
    items, keys_this_run = [], set()
    for feed in config.FEEDS:
        for e in fetch_feed(feed):
            title = clean(e.get("title", ""))
            body = clean(e.get("summary", ""))
            # Truth Social posts often have no real title: use the post text
            if not title or title.lower().startswith("[no title]"):
                title = body[:200]
            key = e.get("id") or e.get("link") or title
            tkey = norm_title(title)
            if not title or key in seen or tkey in seen or tkey in keys_this_run:
                continue
            seen[key] = seen[tkey] = datetime.now(timezone.utc).isoformat()
            keys_this_run.add(tkey)
            published = entry_time(e)
            if published < cutoff:
                continue
            score, topics, assets, direction = score_item(f"{title} {body}", feed["weight"])
            if not topics:
                continue
            items.append({"source": feed["name"], "title": title, "link": e.get("link", ""),
                          "published": published.isoformat(), "score": score,
                          "topics": topics, "assets": assets, "direction": direction})
    items.sort(key=lambda x: x["score"], reverse=True)
    return items


def trim_seen(seen, keep_days=10):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat()
    return {k: v for k, v in seen.items() if v >= cutoff}


# ---------------------------------------------------------------------------
# Prices (Yahoo Finance via yfinance; 1-minute bars are kept ~7 days)
# ---------------------------------------------------------------------------
_price_cache = {}


def minute_bars(ticker):
    if ticker in _price_cache:
        return _price_cache[ticker]
    series = None
    try:
        import yfinance as yf
        df = yf.Ticker(ticker).history(period="7d", interval="1m", auto_adjust=False)
        if df is not None and not df.empty:
            series = df["Close"].dropna()
            series.index = series.index.tz_convert("UTC")
    except Exception as e:
        print(f"Price fetch failed for {ticker}: {e}")
    _price_cache[ticker] = series
    return series


def price_at_or_after(series, when, max_wait_days=4):
    """First bar at/after `when`. For stocks after hours this is the next open,
    which is the realistic price you could actually have traded at."""
    if series is None or series.empty:
        return None, None
    after = series[series.index >= when]
    if after.empty:
        return None, None
    t = after.index[0]
    if t - when > timedelta(days=max_wait_days):
        return None, None
    return t.to_pydatetime(), float(after.iloc[0])


def last_price(ticker):
    s = minute_bars(ticker)
    if s is None or s.empty:
        return None
    return float(s.iloc[-1])


_daily_cache = {}


def daily_bars(ticker):
    if ticker in _daily_cache:
        return _daily_cache[ticker]
    series = None
    try:
        import yfinance as yf
        df = yf.Ticker(ticker).history(period="10d", interval="1d", auto_adjust=False)
        if df is not None and not df.empty:
            series = df["Close"].dropna()
    except Exception as e:
        print(f"Daily price fetch failed for {ticker}: {e}")
    _daily_cache[ticker] = series
    return series


# ---------------------------------------------------------------------------
# Price-move alerts
# ---------------------------------------------------------------------------
def fmt_move(value, absolute=False):
    return f"{value:+.2f} pts" if absolute else f"{value:+.1%}"


def price_move_alerts(state):
    """Alert on big moves even when no news matched. Each move alerts once."""
    now = datetime.now(timezone.utc)
    sent = state.setdefault("price_alerts", {})
    messages = []
    for ticker, label, limits in config.PRICE_WATCH:
        mins = minute_bars(ticker)
        cur = float(mins.iloc[-1]) if mins is not None and not mins.empty else None
        fresh = mins is not None and not mins.empty and now - mins.index[-1].to_pydatetime() < timedelta(hours=2)

        # 1-hour move (only while the market is trading)
        if "1h" in limits and fresh and cur:
            past = mins[mins.index <= mins.index[-1] - timedelta(minutes=60)]
            if not past.empty:
                move = cur / float(past.iloc[-1]) - 1
                if abs(move) >= limits["1h"]:
                    key = f"{ticker}|1h|{'up' if move > 0 else 'down'}"
                    last = sent.get(key)
                    if not last or now - datetime.fromisoformat(last) > timedelta(hours=3):
                        sent[key] = now.isoformat()
                        messages.append(f"{'🚀' if move > 0 else '🔻'} <b>{html.escape(label)}</b> {fmt_move(move)} "
                                        f"in the last hour → {cur:,.2f}")

        # move vs previous close
        if "1d" in limits or "1d_abs" in limits:
            daily = daily_bars(ticker)
            if daily is None or len(daily) < 2:
                continue
            session = daily.index[-1].date()
            if (now.date() - session).days > 4:
                continue
            prev = float(daily.iloc[-2])
            price = cur if (cur and fresh) else float(daily.iloc[-1])
            if "1d_abs" in limits:
                move, hit, absolute = price - prev, abs(price - prev) >= limits["1d_abs"], True
            else:
                move, hit, absolute = price / prev - 1, abs(price / prev - 1) >= limits["1d"], False
            if hit:
                key = f"{ticker}|1d|{session}|{'up' if move > 0 else 'down'}"
                if key not in sent:
                    sent[key] = now.isoformat()
                    messages.append(f"{'📈' if move > 0 else '📉'} <b>{html.escape(label)}</b> {fmt_move(move, absolute)} "
                                    f"vs previous close → {price:,.2f}")
    # forget old keys
    cutoff = now - timedelta(days=5)
    state["price_alerts"] = {k: v for k, v in sent.items() if datetime.fromisoformat(v) >= cutoff}
    if messages:
        send_telegram("⚡ <b>Big price moves</b>\n" + "\n".join(messages) +
                      "\n<i>Check the news before reacting: a move alone isn't a reason.</i>")
    state.setdefault("recent_moves", [])
    state["recent_moves"] = ([{"time": now.isoformat(), "text": m} for m in messages] +
                             [m for m in state["recent_moves"]
                              if datetime.fromisoformat(m["time"]) >= now - timedelta(hours=24)])[:30]


# ---------------------------------------------------------------------------
# Economic calendar
# ---------------------------------------------------------------------------
def parse_event_time(raw):
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if t.tzinfo is None:  # Forex Factory default is US Eastern time
        from zoneinfo import ZoneInfo
        t = t.replace(tzinfo=ZoneInfo("America/New_York"))
    return t.astimezone(timezone.utc)


def load_calendar(state):
    """Fetch at most every 6 hours (the feed asks for gentle use)."""
    now = datetime.now(timezone.utc)
    fetched = state.get("calendar_fetched")
    if fetched and now - datetime.fromisoformat(fetched) < timedelta(hours=6) and state.get("calendar"):
        return state["calendar"]
    try:
        r = requests.get(config.CALENDAR_URL, headers=UA, timeout=20)
        r.raise_for_status()
        events = []
        for ev in r.json():
            if ev.get("country") not in config.CALENDAR_CURRENCIES or ev.get("impact") not in config.CALENDAR_IMPACT:
                continue
            t = parse_event_time(ev.get("date"))
            if t:
                events.append({"title": ev.get("title", ""), "country": ev.get("country"), "time": t.isoformat(),
                               "forecast": ev.get("forecast") or "", "previous": ev.get("previous") or ""})
        state["calendar"], state["calendar_fetched"] = events, now.isoformat()
    except Exception as e:
        print(f"Calendar fetch failed: {e}")
    return state.get("calendar", [])


def fmt_event(ev):
    t = datetime.fromisoformat(ev["time"]).astimezone(HKT)
    extra = []
    if ev["forecast"]:
        extra.append(f"forecast {ev['forecast']}")
    if ev["previous"]:
        extra.append(f"prev {ev['previous']}")
    tail = f" ({', '.join(extra)})" if extra else ""
    return f"{t:%a %H:%M} {ev['country']} {html.escape(ev['title'])}{html.escape(tail)}"


def calendar_heads_up(state, events):
    now = datetime.now(timezone.utc)
    warned = state.setdefault("calendar_warned", [])
    soon = [ev for ev in events
            if timedelta(0) <= datetime.fromisoformat(ev["time"]) - now <= timedelta(minutes=config.CALENDAR_HEADS_UP_MINUTES)
            and f"{ev['country']}|{ev['title']}|{ev['time']}" not in warned]
    if soon:
        send_telegram("⏰ <b>High-impact data coming up</b>\n" + "\n".join("• " + fmt_event(ev) for ev in soon) +
                      "\n<i>Expect volatility around the release.</i>")
        warned += [f"{ev['country']}|{ev['title']}|{ev['time']}" for ev in soon]
    state["calendar_warned"] = warned[-100:]


def update_paper_log(rows):
    now = datetime.now(timezone.utc)
    for r in rows:
        if r["status"] in ("done", "no_data"):
            continue
        s = minute_bars(r["asset"])
        published = datetime.fromisoformat(r["published_utc"])
        if not r["entry_price"]:
            t, p = price_at_or_after(s, published)
            if p is None:
                if now - published > timedelta(days=6):
                    r["status"] = "no_data"
                continue
            r["entry_time"], r["entry_price"] = t.isoformat(), f"{p:.6g}"
        entry_t = datetime.fromisoformat(r["entry_time"])
        entry_p = float(r["entry_price"])
        for col, delta in (("ret_1h", timedelta(hours=1)), ("ret_1d", timedelta(days=1))):
            if r[col] or now < entry_t + delta:
                continue
            _, p = price_at_or_after(s, entry_t + delta)
            if p is not None:
                r[col] = f"{(p / entry_p - 1):.5f}"
        if r["ret_1h"] and r["ret_1d"]:
            r["status"] = "done"
        elif now - entry_t > timedelta(days=6):
            r["status"] = "no_data"
    return rows


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
def fmt_alert(item):
    arrow = {1: "📈 rule says UP", -1: "📉 rule says DOWN", 0: "↔️ direction unclear"}[item["direction"]]
    pub = datetime.fromisoformat(item["published"]).astimezone(HKT).strftime("%d %b %H:%M HKT")
    prices = []
    for a in item["assets"][:5]:
        p = last_price(a)
        prices.append(f"{a} {p:,.2f}" if p else f"{a} n/a")
    return (f"🔔 <b>{html.escape(item['source'])}</b>  (score {item['score']})\n"
            f"{html.escape(item['title'][:400])}\n\n"
            f"Topics: {html.escape(', '.join(item['topics']))}\n"
            f"{arrow}\n"
            f"Prices now: {html.escape(' | '.join(prices))}\n"
            f"Published: {pub}\n"
            f"<a href=\"{html.escape(item['link'], quote=True)}\">Open</a>")


def scorecard(rows):
    """What actually happened after alerts. This is the honest test of the idea."""
    done = [r for r in rows if r["ret_1d"]]
    if not done:
        return "Paper log: not enough finished trades yet (need 1 day after each alert)."
    lines = [f"<b>Paper scorecard</b> ({len(done)} alert-asset pairs with 1-day data)"]
    by_topic = {}
    for r in done:
        by_topic.setdefault(r["topic"], []).append(r)
    for topic, rs in sorted(by_topic.items(), key=lambda kv: -len(kv[1])):
        moves = [abs(float(r["ret_1d"])) for r in rs]
        line = f"• {topic}: n={len(rs)}, avg 1d move {sum(moves) / len(moves):.2%}"
        directional = [r for r in rs if r["direction"] not in ("0", "")]
        if directional:
            pnl = [int(r["direction"]) * float(r["ret_1d"]) - config.COST_PER_TRADE for r in directional]
            wins = sum(1 for x in pnl if x > 0)
            line += f", rule P&L after costs {sum(pnl) / len(pnl):+.2%}/trade, wins {wins}/{len(pnl)}"
        lines.append(html.escape(line))
    lines.append("<i>Small samples mean nothing. Judge after 50+ trades per topic.</i>")
    return "\n".join(lines)


def daily_digest(state, rows):
    now_hkt = datetime.now(HKT)
    today = now_hkt.strftime("%Y-%m-%d")
    if now_hkt.hour < config.DIGEST_HOUR_HKT or state.get("last_digest") == today:
        return
    recent = state.get("recent_items", [])
    lines = [f"☀️ <b>Daily digest — {now_hkt.strftime('%a %d %b')}</b>", ""]

    # calendar: today and tomorrow (HKT)
    events = state.get("calendar", [])
    end = (now_hkt + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
    upcoming = [ev for ev in events
                if now_hkt <= datetime.fromisoformat(ev["time"]).astimezone(HKT) < end]
    lines.append("<b>📅 High-impact data, today & tomorrow (HKT):</b>")
    if upcoming:
        lines += ["• " + fmt_event(ev) for ev in sorted(upcoming, key=lambda e: e["time"])]
    elif state.get("calendar_fetched"):
        lines.append("None scheduled.")
    else:
        lines.append("Calendar unavailable right now.")
    lines.append("")

    moves = state.get("recent_moves", [])
    if moves:
        lines.append("<b>⚡ Big price moves (24h):</b>")
        lines += [m["text"] for m in moves[:8]]
        lines.append("")
    if recent:
        counts = {}
        for it in recent:
            for t in it["topics"]:
                counts[t] = counts.get(t, 0) + 1
        lines.append("<b>Most mentioned (24h):</b> " + html.escape(
            ", ".join(f"{t} ×{n}" for t, n in sorted(counts.items(), key=lambda kv: -kv[1])[:6])))
        lines.append("")
        lines.append("<b>Top headlines:</b>")
        for it in sorted(recent, key=lambda x: -x["score"])[:10]:
            lines.append(f"• [{it['score']}] <a href=\"{html.escape(it['link'], quote=True)}\">"
                         f"{html.escape(it['title'][:140])}</a>")
    else:
        lines.append("No matching news in the last 24h.")
    lines += ["", scorecard(rows), "", "<i>Paper only. Not financial advice.</i>"]
    send_telegram("\n".join(lines))
    state["last_digest"] = today


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    DATA.mkdir(exist_ok=True)
    seen = load_json(SEEN_FILE, {})
    state = load_json(STATE_FILE, {})
    rows = read_log()
    first_run = not seen

    items = collect_new_items(seen)

    if first_run:
        # Don't flood you with everything from the last 6 hours on day one.
        send_telegram("✅ Bot is running. You'll get alerts for new market-moving news from now on, "
                      f"and a digest every day at {config.DIGEST_HOUR_HKT:02d}:00 HKT.")
        items = []
        state["last_digest"] = datetime.now(HKT).strftime("%Y-%m-%d")

    alerts = [i for i in items if i["score"] >= config.ALERT_THRESHOLD][:config.MAX_ALERTS_PER_RUN]
    for item in alerts:
        send_telegram(fmt_alert(item))
        alert_id = f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{len(rows)}"
        for asset in item["assets"]:
            rows.append({"alert_id": alert_id, "published_utc": item["published"], "source": item["source"],
                         "topic": item["topics"][0], "title": item["title"][:200], "asset": asset,
                         "direction": str(item["direction"]), "entry_time": "", "entry_price": "",
                         "ret_1h": "", "ret_1d": "", "status": "open"})

    # keep the last 24h of matched items for the digest
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    recent = [i for i in state.get("recent_items", []) if i["published"] >= cutoff]
    recent += [{k: i[k] for k in ("title", "link", "published", "score", "topics")} for i in items]
    state["recent_items"] = recent[-300:]

    rows = update_paper_log(rows)

    # each of these is independent: one failing must not stop the others
    for step in (lambda: price_move_alerts(state),
                 lambda: calendar_heads_up(state, load_calendar(state))):
        try:
            step()
        except Exception as e:
            print(f"Step failed: {e}")

    daily_digest(state, rows)

    save_json(SEEN_FILE, trim_seen(seen))
    save_json(STATE_FILE, state)
    write_log(rows)
    print(f"Done: {len(items)} matched items, {len(alerts)} alerts, {len(rows)} paper-log rows.")


if __name__ == "__main__":
    sys.exit(main())
