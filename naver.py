"""
한국 지수·종목 실시간 시세 — 네이버 금융 polling (공식 API 아님).
야후는 한국거래소 시세가 약 20분 늦어서, 코스피·코스닥·한국 종목은 이걸로 최근 값을 채움.
실패하면 아무것도 돌려주지 않음 → 그대로 야후 값 사용.
(니케이·항셍은 네이버도 15분 지연이라 쓰지 않음)
"""

import json
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"
BASE = "https://polling.finance.naver.com/api/realtime/domestic/"
IDX = {"^KS11": "KOSPI", "^KQ11": "KOSDAQ"}


def is_kr(sym):
    return sym in IDX or sym.endswith((".KS", ".KQ"))


def _num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except Exception:
        return None


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://m.stock.naver.com/"})
    return json.loads(urllib.request.urlopen(req, timeout=10).read())


def _one(d, t):
    last, cmp = _num(d.get("closePrice")), _num(d.get("compareToPreviousClosePrice"))
    code = str((d.get("compareToPreviousPrice") or {}).get("code") or "")
    if cmp is not None and code in ("4", "5") and cmp > 0:   # 4 하한 · 5 하락
        cmp = -cmp
    try:
        ts = datetime.fromisoformat(d["localTradedAt"]).astimezone(KST)
    except Exception:
        ts = t
    if last is None:
        return None
    return {"last": last, "prev": (last - cmp) if cmp is not None else None, "ts": ts, "status": d.get("marketStatus", "")}


def fetch(symbols, t=None):
    """→ {야후 기호: {last, prev, ts(서울 시각), status}}"""
    t = t or datetime.now(KST)
    syms = sorted({s for s in symbols if is_kr(s)})
    out = {}
    for s in syms:
        if s in IDX:
            for d in _get(BASE + "index/" + IDX[s]).get("datas") or []:
                q = _one(d, t)
                if q:
                    out[s] = q
    codes = {s.split(".")[0]: s for s in syms if s.endswith((".KS", ".KQ"))}
    keys = list(codes)
    for i in range(0, len(keys), 40):
        for d in _get(BASE + "stock/" + ",".join(keys[i:i + 40])).get("datas") or []:
            s = codes.get(str(d.get("itemCode")))
            q = _one(d, t) if s else None
            if q:
                out[s] = q
    return out


def accumulate(series, nv, keep=timedelta(hours=3)):
    """분 단위로 쌓기: series = {기호: [[datetime, 값], ...]} (고쳐 씀)"""
    for s, q in nv.items():
        ts = q["ts"].replace(second=0, microsecond=0)
        arr = series.setdefault(s, [])
        if arr and arr[-1][0] == ts:
            arr[-1][1] = q["last"]
        elif not arr or ts > arr[-1][0]:
            arr.append([ts, q["last"]])
        cut = ts - keep
        while arr and arr[0][0] < cut:
            arr.pop(0)
    return series
