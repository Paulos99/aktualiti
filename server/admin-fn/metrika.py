"""Сводки из Яндекс Метрики (Stat API). Токен только из переменной окружения METRIKA_TOKEN (Lockbox)."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

COUNTER = os.environ.get("METRIKA_COUNTER", "115071024")
GOALS = [("733482734", "Заявки с формы"), ("733482806", "Клики по контактам"), ("733482869", "Переходы в КП")]
MSK = timezone(timedelta(hours=3))
# Дата старта статистики (Москва): всё, что было раньше, считаем тестовым и не показываем.
START = os.environ.get("ANALYTICS_START", "2026-12-15")
_cache = {}


class NoToken(Exception):
    pass


def _get(path, params):
    token = os.environ.get("METRIKA_TOKEN")
    if not token:
        raise NoToken()
    key = path + json.dumps(params, sort_keys=True)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    params = dict(params, ids=COUNTER, accuracy="full")
    url = "https://api-metrika.yandex.net/stat/v1/" + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": "OAuth " + token})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Метрика ответила {e.code}: {e.read()[:200].decode('utf-8', 'replace')}")
    _cache[key] = (time.time(), data)
    return data


def _start():
    try:
        return datetime.strptime(START, "%Y-%m-%d").date()
    except ValueError:
        return datetime.strptime("2026-12-15", "%Y-%m-%d").date()


def _periods(days):
    """Текущий период обрезается до даты старта. compare=False, если прошлый период начинается раньше старта."""
    today = datetime.now(MSK).date()
    start = _start()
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
    }


TOTAL_METRICS = ["ym:s:visits", "ym:s:users", "ym:s:pageviews", "ym:s:bounceRate", "ym:s:avgVisitDurationSeconds"] + \
    [f"ym:s:goal{g}reaches" for g, _ in GOALS]
TOTAL_NAMES = ["visits", "users", "pageviews", "bounce", "duration"] + [f"goal{g}" for g, _ in GOALS]


ZERO_TOTALS = {n: 0 for n in TOTAL_NAMES}


def _totals(d1, d2):
    r = _get("data", {"metrics": ",".join(TOTAL_METRICS), "date1": d1, "date2": d2, "limit": 1})
    return {n: round(v, 2) for n, v in zip(TOTAL_NAMES, r.get("totals") or [0] * len(TOTAL_NAMES))}


def _dim(dim, d1, d2, metric="ym:s:visits", limit=8, filters=None):
    p = {"dimensions": dim, "metrics": metric, "date1": d1, "date2": d2, "limit": limit, "sort": "-" + metric.split(",")[0]}
    if filters:
        p["filters"] = filters
    r = _get("data", p)
    return [{"name": row["dimensions"][0].get("name") or "Не определено", "value": row["metrics"][0]} for row in r.get("data", [])]


def site_summary(days):
    (c1, c2), (p1, p2), info = _periods(days)
    cur = _totals(c1, c2)
    prev = _totals(p1, p2) if info["compare"] else dict(ZERO_TOTALS)
    bt = _get("data/bytime", {"metrics": "ym:s:visits,ym:s:users", "date1": c1, "date2": c2, "group": "day"})
    series = []
    if bt.get("data"):
        vis = bt["data"][0]["metrics"][0]
        usr = bt["data"][0]["metrics"][1]
        for (d, _), v, u in zip(bt.get("time_intervals", []), vis, usr):
            series.append({"date": d, "visits": v, "users": u})
    return {
        "period": dict({"from": c1, "to": c2, "prev_from": p1, "prev_to": p2, "days": days}, **info),
        "current": cur, "previous": prev,
        "goals": [{"id": g, "name": n} for g, n in GOALS],
        "series": series,
        "sources": _dim("ym:s:lastTrafficSource", c1, c2),
        "devices": _dim("ym:s:deviceCategory", c1, c2),
        "pages": _dim("ym:pv:URLPath", c1, c2, metric="ym:pv:pageviews", limit=8),
    }


def _slug(path):
    parts = [p for p in (path or "").split("/") if p]
    return parts[1] if len(parts) >= 2 and parts[0] == "blog" else None


def articles(days):
    (c1, c2), _, info = _periods(days)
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
