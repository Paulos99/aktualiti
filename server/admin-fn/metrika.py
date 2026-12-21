"""Сводки из Яндекс Метрики (Stat API и Management API). Токен только из METRIKA_TOKEN (Lockbox)."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

COUNTER = os.environ.get("METRIKA_COUNTER", "115071024")

# Все 12 JS-целей счётчика 115071024 (обновляются через переменные окружения при необходимости).
LEAD_GOAL = os.environ.get("METRIKA_GOAL_FORM_SUBMIT", "733482734")
GOAL_CONTACT_CLICK = os.environ.get("METRIKA_GOAL_CONTACT_CLICK", "733482806")
GOAL_KP_CLICK = os.environ.get("METRIKA_GOAL_KP_CLICK", "733482869")
GOAL_DEMO_OPEN = os.environ.get("METRIKA_GOAL_DEMO_OPEN", "735354688")
GOAL_DEMO_CHANGE = os.environ.get("METRIKA_GOAL_DEMO_CHANGE", "735354692")
GOAL_BLOG_READ = os.environ.get("METRIKA_GOAL_BLOG_READ", "735354699")
GOAL_LEAD_START = os.environ.get("METRIKA_GOAL_LEAD_START", "735462345")
GOAL_LEAD_ERROR = os.environ.get("METRIKA_GOAL_LEAD_ERROR", "735462369")
GOAL_SCROLL_25 = os.environ.get("METRIKA_GOAL_SCROLL_25", "735462372")
GOAL_SCROLL_50 = os.environ.get("METRIKA_GOAL_SCROLL_50", "735462378")
GOAL_SCROLL_75 = os.environ.get("METRIKA_GOAL_SCROLL_75", "735462421")
GOAL_SCROLL_100 = os.environ.get("METRIKA_GOAL_SCROLL_100", "735462526")

# Единый реестр всех 12 целей: (key, id, название, группа)
ALL_GOALS = [
    ("form_submit", LEAD_GOAL, "Заявки с формы", "leads"),
    ("lead_start", GOAL_LEAD_START, "Начали заполнять форму", "leads"),
    ("lead_error", GOAL_LEAD_ERROR, "Ошибки отправки формы", "leads"),
    ("contact_click", GOAL_CONTACT_CLICK, "Клики по контактам", "contacts"),
    ("kp_click", GOAL_KP_CLICK, "Переходы в КП", "contacts"),
    ("demo_open", GOAL_DEMO_OPEN, "Открыли демо кабинета", "engagement"),
    ("demo_change", GOAL_DEMO_CHANGE, "Меняли данные в демо", "engagement"),
    ("blog_read", GOAL_BLOG_READ, "Дочитали статью блога", "engagement"),
    ("scroll_25", GOAL_SCROLL_25, "Прокрутка 25%", "scroll"),
    ("scroll_50", GOAL_SCROLL_50, "Прокрутка 50%", "scroll"),
    ("scroll_75", GOAL_SCROLL_75, "Прокрутка 75%", "scroll"),
    ("scroll_100", GOAL_SCROLL_100, "Прокрутка 90%", "scroll"),
]
GOALS_BY_KEY = {k: (gid, name, grp) for k, gid, name, grp in ALL_GOALS}

# Обратная совместимость для существующих вызовов и тестов
GOALS = [(LEAD_GOAL, "Заявки с формы"), (GOAL_CONTACT_CLICK, "Клики по контактам"), (GOAL_KP_CLICK, "Переходы в КП")]
EVENT_GOALS = [
    ("demo_open", GOAL_DEMO_OPEN),
    ("demo_change", GOAL_DEMO_CHANGE),
    ("lead_start", GOAL_LEAD_START),
    ("leads", LEAD_GOAL),
]
SLICES = [
    ("source", "Источник", "ym:s:lastTrafficSource"),
    ("utm", "UTM-кампания", "ym:s:UTMCampaign"),
    ("entry", "Страница входа", "ym:s:startURLPath"),
    ("device", "Устройство", "ym:s:deviceCategory"),
    ("geo", "География", "ym:s:regionCityName"),
    ("browser", "Браузер", "ym:s:browserName"),
]
SLICE_ALIASES = {
    "sources": "source",
    "source": "source",
    "utm": "utm",
    "landing_pages": "entry",
    "entry": "entry",
    "devices": "device",
    "device": "device",
    "geo": "geo",
    "geography": "geo",
    "browser": "browser",
    "browsers": "browser",
}
NO_LABEL = "без метки"
MSK = timezone(timedelta(hours=3))
# Дата старта статистики (Москва): всё, что было раньше, считаем тестовым и не показываем.
START = os.environ.get("ANALYTICS_START", "2026-12-15")
_cache = {}
_CACHE_TTL = 300
_MGMT_CACHE_TTL = 600


class NoToken(Exception):
    pass


def _request_json(url, token, cache_key, ttl):
    hit = _cache.get(cache_key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(url, headers={"Authorization": "OAuth " + token})
    last_err = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
            _cache[cache_key] = (time.time(), data)
            return data
        except urllib.error.HTTPError as e:
            body = e.read()[:200].decode("utf-8", "replace")
            if e.code in (429, 502, 503, 504) and attempt == 0:
                time.sleep(0.8)
                last_err = RuntimeError(f"Метрика ответила {e.code}: {body}")
                continue
            raise RuntimeError(f"Метрика ответила {e.code}: {body}")
        except urllib.error.URLError as e:
            if attempt == 0:
                time.sleep(0.5)
                last_err = RuntimeError(f"Сеть Метрики недоступна: {e.reason}")
                continue
            raise RuntimeError(f"Сеть Метрики недоступна: {e.reason}")
    raise last_err


def _get(path, params):
    token = os.environ.get("METRIKA_TOKEN")
    if not token:
        raise NoToken()
    key = "stat:" + path + json.dumps(params, sort_keys=True)
    full_params = dict(params, ids=COUNTER, accuracy="full")
    url = "https://api-metrika.yandex.net/stat/v1/" + path + "?" + urllib.parse.urlencode(full_params)
    return _request_json(url, token, key, _CACHE_TTL)


def _mgmt_get(path, params=None):
    token = os.environ.get("METRIKA_TOKEN")
    if not token:
        raise NoToken()
    p = params or {}
    key = "mgmt:" + path + json.dumps(p, sort_keys=True)
    qs = ("?" + urllib.parse.urlencode(p)) if p else ""
    url = "https://api-metrika.yandex.net/management/v1/" + path + qs
    return _request_json(url, token, key, _MGMT_CACHE_TTL)


def _start():
    try:
        return datetime.strptime(START, "%Y-%m-%d").date()
    except ValueError:
        return datetime.strptime("2026-12-15", "%Y-%m-%d").date()


def _parse_iso(s):
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.strptime(s.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _periods(days, date1=None, date2=None):
    """Текущий период (по days или произвольные date1..date2). compare=False, если прошлый период начинается раньше старта."""
    today = datetime.now(MSK).date()
    start = _start()
    d1, d2 = _parse_iso(date1), _parse_iso(date2)
    if d1 and d2:
        if d1 > d2:
            d1, d2 = d2, d1
        if d2 > today:
            d2 = today
        clipped = d1 < start
        if clipped:
            d1 = start
        if d1 > d2:
            d1 = d2
        span = max(1, (d2 - d1).days + 1)
        p2 = d1 - timedelta(days=1)
        p1 = p2 - timedelta(days=span - 1)
        compare = p1 >= start
        return (d1.isoformat(), d2.isoformat()), (p1.isoformat(), p2.isoformat()), {
            "start": start.isoformat(),
            "clipped": clipped,
            "compare": compare,
            "includes_today": d2 == today,
            "today": today.isoformat(),
            "custom": True,
            "days": span,
        }
    c1 = today - timedelta(days=days - 1)
    clipped = c1 < start
    if clipped:
        c1 = start
    if c1 > today:  # дата старта ещё не наступила
        c1 = today
    p2 = today - timedelta(days=days)
    p1 = p2 - timedelta(days=days - 1)
    compare = p1 >= start
    c2 = today.isoformat()
    return (c1.isoformat(), c2), (p1.isoformat(), p2.isoformat()), {
        "start": start.isoformat(),
        "clipped": clipped,
        "compare": compare,
        "includes_today": c2 == today.isoformat(),
        "today": today.isoformat(),
        "custom": False,
    }


def _pct(part, whole):
    if not whole or whole <= 0:
        return None
    return round(part * 100.0 / whole, 1)


# До 20 метрик в одном запросе Stat API: 6 базовых + 12 reaches = 18.
TOTAL_METRICS = [
    "ym:s:visits", "ym:s:users", "ym:s:pageviews",
    "ym:s:bounceRate", "ym:s:avgVisitDurationSeconds", "ym:s:pageDepth",
] + [f"ym:s:goal{gid}reaches" for _, gid, _, _ in ALL_GOALS if gid]
TOTAL_NAMES = ["visits", "users", "pageviews", "bounce", "duration", "depth"] + [
    f"goal{gid}" for _, gid, _, _ in ALL_GOALS if gid
]
ZERO_TOTALS = {n: 0 for n in TOTAL_NAMES}


def _totals(d1, d2):
    r = _get("data", {"metrics": ",".join(TOTAL_METRICS), "date1": d1, "date2": d2, "limit": 1})
    return {n: round(v, 2) for n, v in zip(TOTAL_NAMES, r.get("totals") or [0] * len(TOTAL_NAMES))}


def _goal_visits(d1, d2):
    """Число визитов с достижением каждой из 12 целей (13 метрик в одном запросе)."""
    live = [(k, gid) for k, gid, _, _ in ALL_GOALS if gid]
    metrics = ["ym:s:visits"] + [f"ym:s:goal{gid}visits" for _, gid in live]
    r = _get("data", {"metrics": ",".join(metrics), "date1": d1, "date2": d2, "limit": 1})
    vals = r.get("totals") or [0] * len(metrics)
    total_visits = int(round(vals[0] or 0))
    by_key = {k: int(round(vals[1 + i] or 0)) for i, (k, _) in enumerate(live)}
    return total_visits, by_key


def _dim(dim, d1, d2, metric="ym:s:visits", limit=8, filters=None):
    p = {"dimensions": dim, "metrics": metric, "date1": d1, "date2": d2, "limit": limit, "sort": "-" + metric.split(",")[0]}
    if filters:
        p["filters"] = filters
    r = _get("data", p)
    return [{"name": row["dimensions"][0].get("name") or "Не определено", "value": row["metrics"][0]} for row in r.get("data", [])]


def events(days, date1=None, date2=None):
    """Все 12 целей и событий Метрики: визиты, достижения, конверсия + глубина прокрутки."""
    (c1, c2), (p1, p2), info = _periods(days, date1, date2)
    cur = _totals(c1, c2)
    prev = _totals(p1, p2) if info["compare"] else None
    total_visits, gvisits = _goal_visits(c1, c2)
    items = []
    for key, gid, name, grp in ALL_GOALS:
        reaches = int(round(cur.get(f"goal{gid}", 0) or 0)) if gid else None
        vis = gvisits.get(key) if gid else None
        prev_r = int(round(prev.get(f"goal{gid}", 0) or 0)) if (prev is not None and gid) else None
        items.append({
            "key": key,
            "id": gid,
            "name": name,
            "group": grp,
            "ready": bool(gid),
            "reaches": reaches,
            "visits": vis,
            "conversion": _pct(vis, total_visits) if vis is not None else None,
            "prev_reaches": prev_r,
        })
    scroll = []
    for pct, key in [(25, "scroll_25"), (50, "scroll_50"), (75, "scroll_75"), (90, "scroll_100")]:
        it = next(x for x in items if x["key"] == key)
        scroll.append({
            "key": key,
            "percent": pct,
            "label": f"{pct}%",
            "visits": it["visits"],
            "reaches": it["reaches"],
            "rate": it["conversion"],
        })
    return {
        "period": dict({"from": c1, "to": c2, "prev_from": p1, "prev_to": p2, "days": days}, **info),
        "visits": total_visits,
        "events": items,
        "scroll": scroll,
    }


def funnel(days, date1=None, date2=None):
    """Воронка: визиты -> 50% -> 75% -> открыли демо -> начали форму -> отправили заявку."""
    (c1, c2), _, info = _periods(days, date1, date2)
    total_visits, gvisits = _goal_visits(c1, c2)
    s50 = gvisits.get("scroll_50", 0)
    s75 = gvisits.get("scroll_75", 0)
    demo = gvisits.get("demo_open", 0)
    demo_chg = gvisits.get("demo_change", 0)
    lstart = gvisits.get("lead_start", 0)
    lsub = gvisits.get("form_submit", 0)

    raw_steps = [
        ("visits", "Визиты на сайт", total_visits, None),
        ("scroll_50", "Доскроллили 50%", s50, total_visits),
        ("scroll_75", "Доскроллили 75%", s75, s50),
        ("demo_open", "Открыли демо кабинета", demo, s75),
        ("lead_start", "Начали заполнять форму", lstart, total_visits),
        ("form_submit", "Отправили заявку", lsub, lstart),
    ]
    steps = []
    for key, label, count, base in raw_steps:
        steps.append({
            "key": key,
            "label": label,
            "visits": count,
            "rate_total": 100.0 if (key == "visits" and total_visits > 0) else _pct(count, total_visits),
            "rate_prev": _pct(count, base) if base is not None else None,
        })
    return {
        "period": dict({"from": c1, "to": c2, "days": days}, **info),
        "visits": total_visits,
        "steps": steps,
        "summary": {
            "lead_conversion": _pct(lsub, total_visits),
            "form_completion": _pct(lsub, lstart),
            "demo_engagement": _pct(demo_chg, demo),
        },
    }


def form_errors(days, date1=None, date2=None):
    """Ошибки отправки формы (lead_error) и прохождение формы (lead_start -> form_submit)."""
    (c1, c2), _, info = _periods(days, date1, date2)
    cur = _totals(c1, c2)
    total_visits, gvisits = _goal_visits(c1, c2)

    def _pair(key):
        gid = GOALS_BY_KEY[key][0]
        return {
            "id": gid,
            "visits": gvisits.get(key, 0),
            "reaches": int(round(cur.get(f"goal{gid}", 0) or 0)),
        }

    ls = _pair("lead_start")
    fs = _pair("form_submit")
    le = _pair("lead_error")
    attempts = ls["reaches"] or (fs["reaches"] + le["reaches"])
    return {
        "period": dict({"from": c1, "to": c2, "days": days}, **info),
        "visits": total_visits,
        "lead_start": ls,
        "form_submit": fs,
        "lead_error": le,
        "start_to_submit_rate": _pct(fs["visits"], ls["visits"]),
        "visit_to_submit_rate": _pct(fs["visits"], total_visits),
        "error_rate": _pct(le["reaches"], attempts),
    }


def metrika_goals(days=30, date1=None, date2=None):
    """Живой список всех целей счётчика из Management API + статистика за период."""
    ev = events(days, date1, date2)
    stats_by_id = {str(e["id"]): e for e in ev["events"] if e.get("id")}
    source = "management_api"
    warning = None
    goals_list = []
    try:
        r = _mgmt_get(f"counter/{COUNTER}/goals")
        for g in r.get("goals", []):
            gid = str(g.get("id", ""))
            st = stats_by_id.get(gid)
            conds = g.get("conditions") or []
            ident = conds[0].get("url") if conds and isinstance(conds[0], dict) else None
            goals_list.append({
                "id": gid,
                "name": g.get("name") or "",
                "type": g.get("type") or "",
                "identifier": ident,
                "tracked_key": st["key"] if st else None,
                "group": st["group"] if st else None,
                "visits": st["visits"] if st else None,
                "reaches": st["reaches"] if st else None,
                "conversion": st["conversion"] if st else None,
            })
    except RuntimeError as e:
        source = "static_fallback"
        warning = str(e)
        for it in ev["events"]:
            goals_list.append({
                "id": it["id"],
                "name": it["name"],
                "type": "action",
                "identifier": it["key"],
                "tracked_key": it["key"],
                "group": it["group"],
                "visits": it["visits"],
                "reaches": it["reaches"],
                "conversion": it["conversion"],
            })
    return {
        "counter": COUNTER,
        "source": source,
        "warning": warning,
        "period": ev["period"],
        "visits": ev["visits"],
        "count": len(goals_list),
        "goals": goals_list,
    }


def site_summary(days, date1=None, date2=None):
    (c1, c2), (p1, p2), info = _periods(days, date1, date2)
    cur = _totals(c1, c2)
    prev = _totals(p1, p2) if info["compare"] else dict(ZERO_TOTALS)
    bt = _get("data/bytime", {"metrics": "ym:s:visits,ym:s:users", "date1": c1, "date2": c2, "group": "day"})
    series = []
    if bt.get("data"):
        vis = bt["data"][0]["metrics"][0]
        usr = bt["data"][0]["metrics"][1]
        for (d, _), v, u in zip(bt.get("time_intervals", []), vis, usr):
            series.append({"date": d, "visits": v, "users": u})
    ev = events(days, date1, date2)
    fn = funnel(days, date1, date2)
    fe = form_errors(days, date1, date2)
    return {
        "period": dict({"from": c1, "to": c2, "prev_from": p1, "prev_to": p2, "days": days}, **info),
        "current": cur,
        "previous": prev,
        "goals": [{"id": g, "name": n} for g, n in GOALS],
        "all_goals": ev["events"],
        "scroll": ev["scroll"],
        "funnel": fn,
        "form": fe,
        "series": series,
        "sources": _dim("ym:s:lastTrafficSource", c1, c2),
        "devices": _dim("ym:s:deviceCategory", c1, c2),
        "pages": _dim("ym:pv:URLPath", c1, c2, metric="ym:pv:pageviews", limit=8),
        "breakdown": sources_events(days, date1=date1, date2=date2),
        "geo": _dim("ym:s:regionCityName", c1, c2),
        "browsers": _dim("ym:s:browserName", c1, c2),
    }


def _slug(path):
    parts = [p for p in (path or "").split("/") if p]
    return parts[1] if len(parts) >= 2 and parts[0] == "blog" else None


def articles(days, date1=None, date2=None):
    (c1, c2), _, info = _periods(days, date1, date2)
    out = {}
    weights = {}
    src_map = {}

    def row(slug):
        return out.setdefault(slug, {
            "views": 0, "users": 0, "entries": 0, "duration": 0, "bounce": 0,
            "depth": 0, "reads": 0, "read_users": 0, "read_rate": None, "sources": [],
        })

    r = _get("data", {"dimensions": "ym:pv:URLPath", "metrics": "ym:pv:pageviews,ym:pv:users",
                      "filters": "ym:pv:URLPath=@'/blog/'", "date1": c1, "date2": c2, "limit": 500})
    for x in r.get("data", []):
        s = _slug(x["dimensions"][0].get("name"))
        if s:
            o = row(s)
            o["views"] += x["metrics"][0]
            o["users"] += x["metrics"][1]

    r = _get("data", {"dimensions": "ym:s:startURLPath",
                      "metrics": "ym:s:visits,ym:s:avgVisitDurationSeconds,ym:s:bounceRate,ym:s:pageDepth",
                      "filters": "ym:s:startURLPath=@'/blog/'", "date1": c1, "date2": c2, "limit": 500})
    for x in r.get("data", []):
        s = _slug(x["dimensions"][0].get("name"))
        if s:
            o = row(s)
            v = x["metrics"][0] or 0
            o["entries"] += v
            w = weights.setdefault(s, [0.0, 0.0, 0.0, 0.0])
            w[0] += v
            w[1] += v * (x["metrics"][1] or 0)
            w[2] += v * (x["metrics"][2] or 0)
            w[3] += v * (x["metrics"][3] or 0)

    for s, (tw, dw, bw, pw) in weights.items():
        if tw > 0:
            o = out[s]
            o["duration"] = round(dw / tw)
            o["bounce"] = round(bw / tw, 1)
            o["depth"] = round(pw / tw, 2)

    try:
        r = _get("data", {"dimensions": "ym:s:paramsLevel1,ym:s:paramsLevel2", "metrics": "ym:s:visits,ym:s:users",
                          "filters": "ym:s:paramsLevel1=='blog_read'", "date1": c1, "date2": c2, "limit": 500})
        for x in r.get("data", []):
            s = x["dimensions"][1].get("name")
            if s:
                o = row(s)
                o["reads"] += x["metrics"][0]
                if len(x["metrics"]) > 1:
                    o["read_users"] += x["metrics"][1]
    except RuntimeError:
        pass

    r = _get("data", {"dimensions": "ym:s:startURLPath,ym:s:lastTrafficSource", "metrics": "ym:s:visits",
                      "filters": "ym:s:startURLPath=@'/blog/'", "date1": c1, "date2": c2, "limit": 500})
    for x in r.get("data", []):
        s = _slug(x["dimensions"][0].get("name"))
        if s:
            row(s)
            nm = x["dimensions"][1].get("name") or "Не определено"
            sm = src_map.setdefault(s, {})
            sm[nm] = sm.get(nm, 0) + x["metrics"][0]

    for s, o in out.items():
        sm = src_map.get(s, {})
        o["sources"] = sorted([{"name": k, "value": v} for k, v in sm.items()], key=lambda z: -z["value"])
        # Сопоставимые сущности: уникальные дочитавшие / уникальные читатели (или визиты / входы)
        if o["users"] > 0 and o["read_users"] > 0:
            o["read_rate"] = round(min(100.0, o["read_users"] / o["users"] * 100.0), 1)
        elif o["entries"] > 0:
            o["read_rate"] = round(min(100.0, o["reads"] / o["entries"] * 100.0), 1)
        elif o["users"] > 0:
            o["read_rate"] = round(min(100.0, o["reads"] / o["users"] * 100.0), 1)
        else:
            o["read_rate"] = None

    return {"period": dict({"from": c1, "to": c2, "days": days}, **info), "articles": out}


def _slice(dim, d1, d2, goals):
    """Одна таблица среза. Значение None = нет данных (цель не создана)."""
    live = [(k, g) for k, g in goals if g]
    metrics = ["ym:s:visits", "ym:s:bounceRate"] + [f"ym:s:goal{g}visits" for _, g in live]
    r = _get("data", {"dimensions": dim, "metrics": ",".join(metrics), "date1": d1, "date2": d2,
                      "limit": 20, "sort": "-ym:s:visits"})
    rows = []
    for row in r.get("data", []):
        name = (row["dimensions"][0] or {}).get("name")
        m = row["metrics"]
        vals = {k: None for k, _ in goals}
        for i, (k, _) in enumerate(live):
            vals[k] = int(m[2 + i] or 0)
        visits = int(m[0] or 0)
        leads = vals.get("leads")
        rows.append(dict({"name": name if name not in (None, "") else NO_LABEL, "empty": name in (None, ""),
                          "visits": visits, "bounce": round(m[1] or 0, 1),
                          "conversion": (round(leads * 100.0 / visits, 1) if visits and leads is not None else None)}, **vals))
    return rows


def sources_events(days, goals=None, slice_key=None, date1=None, date2=None):
    """Отчёт «Источники и события»: срезы × визиты, отказы, демо, заявки, конверсия.
    status: ok | empty (визитов нет, честный 0) | error (ошибка интеграции)."""
    goals = goals if goals is not None else EVENT_GOALS
    (c1, c2), _, info = _periods(days, date1, date2)
    target = SLICE_ALIASES.get(slice_key) if slice_key and slice_key != "all" else None
    selected = [s for s in SLICES if target is None or s[0] == target]
    out = {"period": {"from": c1, "to": c2, "days": days, **info},
           "goals": [{"key": k, "ready": bool(g)} for k, g in goals], "slices": []}
    for key, title, dim in selected:
        item = {"key": key, "title": title}
        try:
            rows = _slice(dim, c1, c2, goals)
            item.update({"status": "ok" if rows else "empty", "rows": rows})
        except RuntimeError as e:
            item.update({"status": "error", "error": str(e), "rows": []})
        out["slices"].append(item)
    return out


def breakdown(days, slice_key=None, date1=None, date2=None):
    """Срезы по источникам, UTM, страницам входа, устройствам, географии и браузерам."""
    return sources_events(days, slice_key=slice_key, date1=date1, date2=date2)
