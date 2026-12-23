#!/usr/bin/env python3
"""Render the weather section of a Kindle dashboard as a grayscale PNG.

Size is 600x800 (Kindle 10th gen, portrait). The area between the weather
and the joke/word box is left empty for the to-do list.

Weather comes from Open-Meteo (free, no API key).

  python3 render_weather.py --demo                       # sample data
  python3 render_weather.py --lat 40.71 --lon -74.01 --name Home
"""
import argparse
import json
import time
import math
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

import fun

W, H = 600, 800
BLACK, GRAY, WHITE = 0, 90, 255
L, R, T, B = 20, 580, 20, 780  # outer box

FONTS = {
    "regular": ["/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "bold": ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "italic": ["/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
               "/System/Library/Fonts/Supplemental/Arial Italic.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"],
}


def font(size, style="regular"):
    for path in FONTS[style]:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def fit(d, text, size, max_w, style="regular"):
    """Largest font (<= size) whose text fits in max_w pixels."""
    while size > 10 and d.textlength(text, font=font(size, style)) > max_w:
        size -= 1
    return font(size, style)


# ---------- icons (same set as before) ----------

def describe(code):
    if code == 0:
        return "Clear", "clear"
    if code in (1, 2):
        return ("Mostly Clear" if code == 1 else "Partly Cloudy"), "partly"
    if code == 3:
        return "Overcast", "cloud"
    if code in (45, 48):
        return "Fog", "fog"
    if code in (51, 53, 55, 56, 57):
        return "Drizzle", "rain"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "Rain", "rain"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow", "snow"
    if code in (95, 96, 99):
        return "Thunderstorm", "storm"
    return "Unknown", "cloud"


def cloud(d, cx, cy, s, fill):
    d.ellipse([cx - 0.47 * s, cy - 0.17 * s, cx - 0.03 * s, cy + 0.27 * s], fill=fill)
    d.ellipse([cx - 0.30 * s, cy - 0.40 * s, cx + 0.30 * s, cy + 0.20 * s], fill=fill)
    d.ellipse([cx + 0.05 * s, cy - 0.20 * s, cx + 0.47 * s, cy + 0.27 * s], fill=fill)
    d.rectangle([cx - 0.25 * s, cy + 0.05 * s, cx + 0.25 * s, cy + 0.27 * s], fill=fill)


def sun(d, cx, cy, r, width):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=BLACK, width=width)
    for i in range(8):
        a = math.radians(i * 45)
        d.line([cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35,
                cx + math.cos(a) * r * 1.8, cy + math.sin(a) * r * 1.8],
               fill=BLACK, width=width)


def icon(d, kind, cx, cy, s):
    w = max(2, int(s / 22))
    if kind == "clear":
        sun(d, cx, cy, s * 0.22, w)
    elif kind == "partly":
        sun(d, cx - s * 0.18, cy - s * 0.18, s * 0.16, w)
        cloud(d, cx + s * 0.06, cy + s * 0.1, s * 1.12, WHITE)
        cloud(d, cx + s * 0.06, cy + s * 0.1, s, BLACK)
    elif kind == "cloud":
        cloud(d, cx, cy, s, BLACK)
    elif kind == "fog":
        for i in range(4):
            y = cy - s * 0.25 + i * s * 0.17
            d.line([cx - s * 0.4, y, cx + s * 0.4, y], fill=BLACK, width=w + 1)
    elif kind in ("rain", "storm"):
        cloud(d, cx, cy - s * 0.15, s, BLACK)
        if kind == "storm":
            bolt = [(cx + 0.04 * s, cy + 0.08 * s), (cx - 0.1 * s, cy + 0.32 * s),
                    (cx, cy + 0.32 * s), (cx - 0.08 * s, cy + 0.5 * s),
                    (cx + 0.14 * s, cy + 0.24 * s), (cx + 0.04 * s, cy + 0.24 * s)]
            d.polygon(bolt, fill=BLACK, outline=WHITE)
        else:
            for dx in (-0.25, 0.0, 0.25):
                x = cx + dx * s
                d.line([x + 0.05 * s, cy + 0.2 * s, x - 0.05 * s, cy + 0.42 * s],
                       fill=BLACK, width=w + 1)
    elif kind == "snow":
        cloud(d, cx, cy - s * 0.15, s, BLACK)
        for dx in (-0.25, 0.0, 0.25):
            x, y, r = cx + dx * s, cy + 0.34 * s, s * 0.05
            d.ellipse([x - r, y - r, x + r, y + r], fill=BLACK)


# ---------- data ----------

SLOTS = [("7am - 10am", 7, 10), ("11am - 2pm", 11, 14),
         ("3pm - 6pm", 15, 18), ("7pm - 10pm", 19, 22)]  # [start, end) hours


def fetch(lat, lon):
    params = {
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 2,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "hourly": "temperature_2m,precipitation_probability",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,precipitation_sum,sunrise,sunset",
        "temperature_unit": "fahrenheit", "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "kindle-weather-dashboard/1.0"})
    last = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.load(resp)
        except Exception as e:  # 429 and network hiccups: wait and retry
            last = e
            time.sleep(10 * (attempt + 1))
    raise last


def demo_data():
    now = datetime.now(ZoneInfo("America/New_York")).date()
    today = now.isoformat()
    tomorrow = (now + timedelta(days=1)).isoformat()
    temps = [24, 23, 23, 22, 22, 23, 25, 28, 31, 33, 35, 37,
             38, 38, 37, 35, 33, 31, 29, 28, 27, 26, 25, 24]
    rain = [5, 5, 5, 5, 5, 5, 10, 10, 15, 20, 20, 25,
            25, 25, 20, 20, 15, 15, 10, 10, 10, 10, 5, 5]
    return {
        "timezone": "America/New_York",
        "current": {"temperature_2m": 31.4, "apparent_temperature": 24.8,
                    "weather_code": 2, "wind_speed_10m": 9.6},
        "hourly": {"time": [f"{today}T{h:02d}:00" for h in range(24)],
                   "temperature_2m": temps, "precipitation_probability": rain},
        "daily": {"time": [today, tomorrow],
                  "weather_code": [2, 61],
                  "temperature_2m_max": [38, 41], "temperature_2m_min": [22, 28],
                  "precipitation_probability_max": [25, 70],
                  "precipitation_sum": [0.1, 0.4],
                  "sunrise": [f"{today}T07:12", f"{tomorrow}T07:13"],
                  "sunset": [f"{today}T16:31", f"{tomorrow}T16:32"]},
    }


def slot_values(data):
    day = data["daily"]["time"][0]
    hourly = data["hourly"]
    out = []
    for label, start, end in SLOTS:
        idx = [i for i, t in enumerate(hourly["time"])
               if t.startswith(day) and start <= int(t[11:13]) < end]
        temp = round(sum(hourly["temperature_2m"][i] for i in idx) / len(idx))
        rain = max(hourly["precipitation_probability"][i] for i in idx)
        out.append((label, temp, rain))
    return out


# ---------- drawing ----------

def clock(iso):
    dt = datetime.fromisoformat(iso)
    return f"{dt.hour % 12 or 12}:{dt:%M}{'am' if dt.hour < 12 else 'pm'}"



def hline(d, y, dotted=False):
    if not dotted:
        d.line([L, y, R, y], fill=BLACK, width=2)
        return
    for x in range(L + 2, R, 6):
        d.line([x, y, x + 2, y], fill=BLACK, width=1)


# ---------- to-do list (Todoist) ----------

def fetch_todos(token):
    """Active Todoist tasks as dicts: {text, due (YYYY-MM-DD or None), priority (1-4)}."""
    req = urllib.request.Request(
        "https://api.todoist.com/api/v1/tasks?limit=200",
        headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.load(resp)
    items = body.get("results", []) if isinstance(body, dict) else body
    tasks = []
    for t in items:
        due = (t.get("due") or {}).get("date")
        tasks.append({"text": t.get("content", ""),
                      "due": due[:10] if due else None,
                      "priority": t.get("priority", 1)})
    # soonest due first (no date last), then higher priority (4 = urgent) first
    tasks.sort(key=lambda t: (t["due"] is None, t["due"] or "", -t["priority"]))
    return tasks


def demo_todos():
    today = datetime.now(ZoneInfo("America/New_York")).date()
    tomorrow = today + timedelta(days=1)
    return [
        {"text": "Call the dentist", "due": (today - timedelta(days=1)).isoformat(), "priority": 4},
        {"text": "Pick up dry cleaning", "due": today.isoformat(), "priority": 2},
        {"text": "Take out the recycling", "due": today.isoformat(), "priority": 1},
        {"text": "Buy birthday gift for Sam", "due": tomorrow.isoformat(), "priority": 3},
        {"text": "Renew car registration", "due": (today + timedelta(days=4)).isoformat(), "priority": 1},
        {"text": "Book flights", "due": None, "priority": 1},
    ]


def due_label(due, today):
    if not due:
        return ""
    d = datetime.strptime(due, "%Y-%m-%d").date()
    if d < today:
        return "Overdue"
    if d == today:
        return "Today"
    if d == today + timedelta(days=1):
        return "Tomorrow"
    return f"{d:%b} {d.day}"


TODO_TOP = 396


def draw_todos(d, tasks, today, bottom):
    """Fills the space between the weather box and the headlines box (which starts at `bottom`)."""
    d.text((L + 14, TODO_TOP + 24), "To-Do", font=font(22, "bold"), fill=BLACK, anchor="lm")
    if tasks is None:
        d.text((L + 14, TODO_TOP + 70), "Couldn't load tasks right now.",
               font=font(17, "italic"), fill=GRAY, anchor="lm")
        return
    d.text((R - 14, TODO_TOP + 24), f"{len(tasks)} open", font=font(15, "italic"),
           fill=BLACK, anchor="rm")
    if not tasks:
        d.text((L + 14, TODO_TOP + 70), "All clear. Nothing to do!",
               font=font(18, "italic"), fill=BLACK, anchor="lm")
        return
    step, y0 = 28, TODO_TOP + 50
    rows = max(3, (bottom - 13 - y0) // step + 1)  # as many rows as the space allows
    shown = tasks if len(tasks) <= rows else tasks[:rows - 1]
    for i, t in enumerate(shown):
        y = y0 + i * step
        d.rectangle([L + 16, y - 8, L + 32, y + 8], outline=BLACK, width=2)
        label = due_label(t["due"], today)
        lw = d.textlength(label, font=font(15, "italic")) + 12 if label else 0
        bold = t["priority"] == 4
        f = font(18, "bold" if bold else "regular")  # same size for every task
        avail = R - 14 - (L + 44) - lw
        text = t["text"]
        if d.textlength(text, font=f) > avail:
            while len(text) > 1 and d.textlength(text + "...", font=f) > avail:
                text = text[:-1]
            text = text.rstrip() + "..."
        d.text((L + 44, y), text, font=f, fill=BLACK, anchor="lm")
        if label:
            d.text((R - 14, y), label, font=font(15, "italic"), fill=BLACK, anchor="rm")
    if len(tasks) > rows:
        d.text((L + 44, y0 + (rows - 1) * step), f"+ {len(tasks) - (rows - 1)} more",
               font=font(16, "italic"), fill=BLACK, anchor="lm")


def round15(dt):
    """Round a datetime to the nearest 15 minutes."""
    dt = dt.replace(second=0, microsecond=0)
    return dt + timedelta(minutes=(round(dt.minute / 15) * 15) - dt.minute)


def wrap(d, text, f, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if d.textlength(trial, font=f) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ---------- headlines (New York Times RSS): a morning and an evening edition ----------
# Each edition is 3 stories (the top one from 3 different topics). It is pulled at the first
# refresh after its time and then stays on screen until the next edition is due.

RSS = "https://rss.nytimes.com/services/xml/rss/nyt/"
EDITIONS = {
    "morning": [("Politics", [RSS + "Politics.xml"]),
                ("Tech", [RSS + "Technology.xml"]),
                # NYT's own Sports.xml is empty these days; its sports news lives in The Athletic's feed
                ("Sports", ["https://www.nytimes.com/athletic/rss/news/", RSS + "Sports.xml"])],
    "evening": [("Food", [RSS + "DiningandWine.xml"]),
                ("Most Popular", [RSS + "MostViewed.xml"]),
                ("Book Review", [RSS + "Books/Review.xml"])],
}
EDITION_TIMES = {"morning": (6, 45), "evening": (20, 0)}  # New York time
STATE_URL = "https://claudemadethis.github.io/kindle-weather/headlines.json"
NEWS_FONT, NEWS_STEP, NEWS_GAP = 16, 18, 5
UA = {"User-Agent": "kindle-weather-dashboard/1.0"}


def fmt_time(dt):
    return f"{dt.hour % 12 or 12}:{dt:%M}{'am' if dt.hour < 12 else 'pm'}"


def current_edition(now):
    """(name, pull time) of the most recent edition that is due, in New York time."""
    def at(day, hm):
        return datetime(day.year, day.month, day.day, hm[0], hm[1], tzinfo=now.tzinfo)
    today = now.date()
    if now >= at(today, EDITION_TIMES["evening"]):
        return "evening", at(today, EDITION_TIMES["evening"])
    if now >= at(today, EDITION_TIMES["morning"]):
        return "morning", at(today, EDITION_TIMES["morning"])
    return "evening", at(today - timedelta(days=1), EDITION_TIMES["evening"])


def parse_feed(xml_bytes):
    """The first story of an RSS feed as {title, url} (tracking part of the link removed)."""
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip().split("?")[0]
        if title:
            return {"title": title, "url": link}
    raise ValueError("feed has no stories")


def fetch_story(urls):
    """First story from the first feed in `urls` that works."""
    last = None
    for url in urls:
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as resp:
                    return parse_feed(resp.read())
            except ValueError as e:      # an empty feed will not fix itself in 10 seconds
                last = e
                break
            except Exception as e:
                last = e
                time.sleep(3 * (attempt + 1))
    raise last


def load_state(url):
    """The headlines.json published by the previous run (that is how editions stay put).
    None on the very first run or if the site can't be reached."""
    for attempt in range(3):
        try:
            req = urllib.request.Request(f"{url}?cb={int(time.time())}", headers=UA)  # skip CDN cache
            with urllib.request.urlopen(req, timeout=20) as resp:
                state = json.load(resp)
            return state if isinstance(state, dict) else None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
        time.sleep(3)
    return None


def get_news(now, state):
    """The current edition: reuse what was already pulled for it, fetch only what is missing."""
    name, boundary = current_edition(now)
    eid = f"{boundary:%Y-%m-%d}-{name}"
    same = state if state and state.get("edition_id") == eid else None
    old = {a.get("section"): a for a in (same or {}).get("articles", [])}
    articles, fetched = [], 0
    for label, urls in EDITIONS[name]:
        keep = old.get(label)
        if keep and keep.get("title"):
            articles.append(keep)
            continue
        try:
            articles.append({"section": label, **fetch_story(urls)})
            fetched += 1
        except Exception as e:
            print(f"News error ({label}):", e)
            articles.append({"section": label, "title": None, "url": None})
    if same is None and fetched == 0 and state and state.get("articles"):
        return state   # nothing new came through: keep showing the last edition, try again next run
    pulled = (same or {}).get("pulled") or now.isoformat()
    return {"edition_id": eid, "edition": name, "pulled": pulled, "articles": articles}


def demo_news(now):
    arts = [("Politics", "Sample politics headline: a short one"),
            ("Tech", "Sample tech headline is a medium-length story title that needs a second line"),
            ("Sports", "Sample sports headline is deliberately far too long so that it has to be cut off "
                       "with dots after two lines of text because nobody has room for all of this")]
    return {"edition_id": "demo", "edition": "morning", "pulled": now.isoformat(),
            "articles": [{"section": s, "title": t, "url": f"https://example.com/{i}"}
                         for i, (s, t) in enumerate(arts, 1)]}


def write_headlines(news, path, now):
    """Plain-text copy of the same stories, for texting (published next to the image)."""
    arts = [a for a in (news or {}).get("articles", []) if a.get("title")]
    if not arts:
        text = "Top New York Times stories are unavailable right now.\n"
    else:
        pulled = datetime.fromisoformat(news["pulled"]).astimezone(now.tzinfo)
        lines = [f"{news['edition'].capitalize()} edition: {len(arts)} New York Times stories "
                 f"(pulled {pulled:%a %b} {pulled.day}, {fmt_time(pulled)} ET)", ""]
        for i, a in enumerate(arts, 1):
            lines += [f"{i}. {a['section']}: {a['title']}", f"   {a['url']}"]
        text = "\n".join(lines) + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def wrap_labeled(d, label, title, f, fb, max_w):
    """Break "Label: title" into at most 2 lines, label in bold. A line is a list of (word, font)."""
    space = d.textlength(" ", font=f)

    def width(ws):
        return sum(d.textlength(w, font=wf) for w, wf in ws) + space * (len(ws) - 1)

    words = [(w, fb) for w in (label + ":").split()] + [(w, f) for w in title.split()]
    lines, cur = [], []
    for w, wf in words:
        if cur and width(cur + [(w, wf)]) > max_w:
            lines.append(cur)
            cur = []
        cur.append((w, wf))
    if cur:
        lines.append(cur)
    if len(lines) > 2:
        last = lines[1]
        while True:
            w, wf = last[-1]
            trial = last[:-1] + [(w + "...", wf)]
            if width(trial) <= max_w or (len(last) == 1 and len(w) <= 1):
                break
            last = last[:-1] if len(last) > 1 else [(w[:-1], wf)]
        lines = [lines[0], trial]
    return lines


def news_layout(d, news):
    """Returns (blocks, height). blocks is one list of lines per story, or None if nothing loaded."""
    arts = (news or {}).get("articles") or []
    if not any(a.get("title") for a in arts):
        return None, 28 + NEWS_STEP + NEWS_GAP + 6
    f, fb = font(NEWS_FONT), font(NEWS_FONT, "bold")
    max_w = R - 14 - (L + 36)
    blocks = [wrap_labeled(d, a["section"], a.get("title") or "Couldn't load this one.", f, fb, max_w)
              for a in arts]
    return blocks, 28 + sum(len(b) * NEWS_STEP + NEWS_GAP for b in blocks) + 6


def draw_news(d, blocks, top, news, now):
    hline(d, top)
    edition = (news or {}).get("edition")
    head = "TOP STORIES  \u00b7  NYT" + (f"  \u00b7  {edition.upper()} EDITION" if edition else "")
    d.text((L + 14, top + 14), head, font=font(13, "bold"), fill=GRAY, anchor="lm")
    if blocks is None:
        d.text((L + 14, top + 28), "Couldn't load headlines right now.",
               font=font(NEWS_FONT, "italic"), fill=BLACK, anchor="la")
        return
    pulled = datetime.fromisoformat(news["pulled"]).astimezone(now.tzinfo)
    day = "" if pulled.date() == now.date() else f"{pulled:%a} "
    d.text((R - 14, top + 14), f"pulled {day}{fmt_time(pulled)}", font=font(13, "italic"),
           fill=GRAY, anchor="rm")
    f, fb = font(NEWS_FONT), font(NEWS_FONT, "bold")
    space = d.textlength(" ", font=f)
    y = top + 28
    for i, lines in enumerate(blocks, 1):
        d.text((L + 14, y), f"{i}.", font=fb, fill=BLACK, anchor="la")
        for j, line in enumerate(lines):
            x = L + 36
            for w, wf in line:
                d.text((x, y + j * NEWS_STEP), w, font=wf, fill=BLACK, anchor="la")
                x += d.textlength(w, font=wf) + space
        y += len(lines) * NEWS_STEP + NEWS_GAP


FUN_TOP = 700  # top of the joke / word box (every joke and word fits in 2 lines)


def draw_fun(d, now):
    kind, item = fun.pick(now)
    hline(d, FUN_TOP)
    d.text((L + 14, FUN_TOP + 14), "JOKE" if kind == "joke" else "WORD",
           font=font(13, "bold"), fill=GRAY, anchor="lm")
    x, max_w = L + 14, R - L - 28
    top, bottom = FUN_TOP + 28, B - 6
    for size in range(18, 12, -1):
        f, fi = font(size), font(size, "italic")
        step = size + 4
        if kind == "joke":
            blocks = [(l, f) for l in wrap(d, item[0], f, max_w)]
            blocks += [(l, fi) for l in wrap(d, item[1], fi, max_w)]
        else:
            word, pos, meaning = item
            blocks = [(f"{word}  ({pos})", font(size + 3, "bold"))]
            blocks += [(l, f) for l in wrap(d, meaning, f, max_w)]
        if top + len(blocks) * step <= bottom + 2:
            break
    for i, (line, lf) in enumerate(blocks):
        d.text((x, top + i * step), line, font=lf, fill=BLACK, anchor="la")


def render(data, name, out, todos=None, news=None):
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    cur, daily = data["current"], data["daily"]

    d.rectangle([L, T, R, B], outline=BLACK, width=2)

    # header
    now = datetime.now(ZoneInfo(data.get("timezone", "America/New_York")))
    stamp = round15(now)
    stamp_txt = f"{stamp.hour % 12 or 12}:{stamp:%M}{'am' if stamp.hour < 12 else 'pm'}"
    # date big on top, place name underneath; both stay clear of the "Updated" block on the right
    right_w = max(d.textlength(stamp_txt, font=font(28, "bold")), d.textlength("Updated", font=font(14, "italic")))
    max_w = (R - 14 - right_w) - 12 - (L + 14)
    day0 = datetime.strptime(daily["time"][0], "%Y-%m-%d")
    date_txt = f"{day0:%A, %B} {day0.day}"
    d.text((L + 14, T + 10), date_txt, font=fit(d, date_txt, 31, max_w, "bold"), fill=BLACK)
    d.text((L + 14, T + 54), name, font=fit(d, name, 16, max_w), fill=BLACK)
    d.text((R - 14, T + 22), "Updated", font=font(14, "italic"), fill=BLACK, anchor="rm")
    d.text((R - 14, T + 52), stamp_txt, font=font(28, "bold"), fill=BLACK, anchor="rm")
    hline(d, 108)

    # current conditions (y 108-268)
    label, kind = describe(cur["weather_code"])
    icon(d, kind, 90, 192, 108)
    mid = 258  # centre of the temperature / condition column
    d.text((mid, 154), f"{round(cur['temperature_2m'])}\u00b0", font=font(60, "bold"),
           fill=BLACK, anchor="mm")
    d.text((mid, 205), label, font=font(21, "bold"), fill=BLACK, anchor="mm")
    feels = f"Feels {round(cur['apparent_temperature'])}\u00b0 / Wind {round(cur['wind_speed_10m'])} MPH"
    d.text((mid, 236), feels, font=fit(d, feels, 16, 168, "italic"), fill=BLACK, anchor="mm")

    # time slots as aligned columns: label  temp / rain% rain
    slots = slot_values(data)
    x0, avail = 350, R - 14 - 350
    gaps = (14, 8, 8, 6)  # label>temp, temp>slash, slash>rain, rain>word
    for size in range(16, 11, -1):
        sf = font(size)
        tl = lambda s: d.textlength(s, font=sf)
        lw = max(tl(lab) for lab, _, _ in slots)
        tw = max(tl(f"{t}\u00b0") for _, t, _ in slots)
        rw = max(tl(f"{r}%") for _, _, r in slots)
        total = lw + tw + tl("/") + rw + tl("rain") + sum(gaps)
        if total <= avail:
            break
    x_temp_r = x0 + lw + gaps[0] + tw                    # temps right-aligned here
    x_slash = x_temp_r + gaps[1]
    x_rain_r = x_slash + tl("/") + gaps[2] + rw          # rain % right-aligned here
    x_word = x_rain_r + gaps[3]
    for i, (lab, t, r) in enumerate(slots):
        y = 143 + i * 30
        d.text((x0, y), lab, font=sf, fill=BLACK, anchor="lm")
        d.text((x_temp_r, y), f"{t}\u00b0", font=sf, fill=BLACK, anchor="rm")
        d.text((x_slash, y), "/", font=sf, fill=BLACK, anchor="lm")
        d.text((x_rain_r, y), f"{r}%", font=sf, fill=BLACK, anchor="rm")
        d.text((x_word, y), "rain", font=sf, fill=BLACK, anchor="lm")
    hline(d, 268)

    # Today / Tomorrow rows
    for i, dname in enumerate(("Today", "Tomorrow")):
        top = 268 + i * 64
        cy = top + 32
        _, k = describe(daily["weather_code"][i])
        d.text((105, cy - 9), dname, font=font(22, "bold"), fill=BLACK, anchor="mm")
        sun_txt = f"Rise {clock(daily['sunrise'][i])} / Set {clock(daily['sunset'][i])}"
        d.text((105, cy + 15), sun_txt, font=fit(d, sun_txt, 15, 160, "italic"),
               fill=BLACK, anchor="mm")
        icon(d, k, 235, cy, 50)
        hi, lo = round(daily["temperature_2m_max"][i]), round(daily["temperature_2m_min"][i])
        d.text((345, cy), f"{hi}\u00b0 / {lo}\u00b0", font=font(22, "bold"), fill=BLACK,
               anchor="mm")
        rain_txt = (f"{daily['precipitation_probability_max'][i]}% rain / "
                    f"{daily['precipitation_sum'][i]:.1f} in")
        d.text((R - 20, cy), rain_txt, font=fit(d, rain_txt, 18, 150),
               fill=BLACK, anchor="rm")
        if i == 0:
            hline(d, top + 64, dotted=True)
    hline(d, 268 + 128)

    # bottom to top: joke box (fixed), headlines (as tall as they need), to-do gets the rest
    blocks, news_h = news_layout(d, news)
    news_top = FUN_TOP - news_h
    draw_todos(d, todos, now.date(), news_top)
    draw_news(d, blocks, news_top, news, now)
    draw_fun(d, now)
    img.save(out)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lat", type=float, default=40.71)
    p.add_argument("--lon", type=float, default=-74.01)
    p.add_argument("--name", default="Home")
    p.add_argument("--out", default="weather.png")
    p.add_argument("--demo", action="store_true", help="use sample data (no internet)")
    p.add_argument("--state-url", default=STATE_URL, help="where last run's headlines.json is published")
    a = p.parse_args()
    data = demo_data() if a.demo else fetch(a.lat, a.lon)
    now = datetime.now(ZoneInfo(data.get("timezone", "America/New_York")))
    if a.demo:
        todos, news = demo_todos(), demo_news(now)
    else:
        token = os.environ.get("TODOIST_TOKEN")
        try:
            todos = fetch_todos(token) if token else None
        except Exception as e:  # never let a Todoist hiccup break the weather image
            print("Todoist error:", e)
            todos = None
        state = load_state(a.state_url)
        try:
            news = get_news(now, state)
        except Exception as e:  # nor a news hiccup: keep whatever was published last time
            print("News error:", e)
            news = state
    print("Wrote", render(data, a.name, a.out, todos, news))
    out_dir = os.path.dirname(os.path.abspath(a.out))
    write_headlines(news, os.path.join(out_dir, "headlines.txt"), now)
    if news:
        with open(os.path.join(out_dir, "headlines.json"), "w", encoding="utf-8") as fh:
            json.dump(news, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
