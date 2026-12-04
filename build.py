# -*- coding: utf-8 -*-
"""把「夜秣git副业雷达」的产出，拼成这个 H5 的数据层。

做三件事：
  1. 读技能目录的 data/last_picks.json（当天榜单 + 已精修的说明）
  2. 叠加 content/hustle-YYYY-MM-DD.json（副业方案，雷达本身没有这一层）
  3. 写 data/days/YYYY-MM-DD.json，再把所有天合成 data.js

为什么不让 index.html 直接 fetch JSON：
  双击打开的 file:// 页面，fetch 会被浏览器拦（CORS）。
  写成 window.RADAR = {...} 的 data.js，双击就能看，发给别人也能看。

用法：
  python build.py                 # 用 last_picks.json 里的日期
  python build.py --date 2026-12-04
  python build.py --from-archive  # 从 data/archive 重建全部历史（补天用）
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 雷达脚本跟着仓库走（vendored 在 tools/radar），不再依赖本机技能目录。
# 本机想复用 ~/.workbuddy 里那份，设 RADAR_HOME 覆盖即可。
SKILL = Path(os.environ.get("RADAR_HOME") or (HERE / "tools" / "radar")).resolve()
DATA = SKILL / "data"
DAYS = HERE / "data" / "days"


def load(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def dump(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def clean(s):
    """GitHub 的 desc 里带 &amp; 这类实体，浏览器里会原样显示。"""
    if not s:
        return ""
    return (s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
             .replace("&quot;", '"').replace("&#39;", "'").strip())


VERDICT_BY_GRADE = {"S": "强", "A": "中", "B": "弱", "C": "弱"}


def auto_hustle(r):
    """没人精修的日子，用雷达自己的 pitch 兜出一层「往哪收钱」。

    只写雷达真实产出的字段（买家 / 交付方式 / 工时），报价一栏不编数字，
    并打上 auto 标记，页面会显示「自动版」。
    宁可承认这是机器判的，也不要假装成人工分析。
    """
    p = r.get("pitch") or {}
    if not p.get("buyer") and not p.get("deliver"):
        return {}
    money = []
    if p.get("deliver"):
        money.append({"model": "一次性交付", "price": "按项目报价", "how": p["deliver"]})
    if p.get("deliver_alt"):
        money.append({"model": "长期服务", "price": "按月报价", "how": p["deliver_alt"]})
    return {
        "verdict": VERDICT_BY_GRADE.get(r.get("grade") or "C", "弱"),
        "hook": p.get("change") or f"买家是{p.get('buyer')}。",
        "money": money,
        "first_step": "",
        "steps": [],
        "risk": "",
        "asset": "",
        "assetUrl": "",
        "auto": True,
    }


def pick_payload(r, rank, hustle_map):
    a = r.get("analy") or {}
    p = r.get("pitch") or {}
    fn = r.get("full_name", "")
    h = hustle_map.get(fn) or auto_hustle(r)
    return {
        "rank": rank,
        "full_name": fn,
        "name": r.get("name") or fn.split("/")[-1],
        "url": r.get("url") or f"https://github.com/{fn}",
        "title": clean(a.get("zh") or r.get("desc") or ""),
        "desc_en": clean(a.get("en") or r.get("desc") or ""),
        "plain": clean(a.get("plain") or ""),
        "lang": r.get("lang") or "",
        "license": r.get("license") or "",
        "stars": r.get("stars") or 0,
        "forks": r.get("forks") or 0,
        "gained": r.get("gained") or 0,
        "score": r.get("score") or 0,
        "grade": r.get("grade") or "C",
        "form": r.get("form") or "",
        "hours": p.get("hours") or 0,
        "risk": clean(a.get("risk") or r.get("risk") or ""),
        "suspect": clean(r.get("suspect") or ""),
        "usage": [clean(x) for x in (a.get("usage") or [])],
        "how": [clean(x) for x in (a.get("how") or [])],
        "gap": clean(a.get("gap") or p.get("change") or ""),
        "buyer": clean(a.get("buyer") or p.get("buyer") or ""),
        "why": clean(a.get("why") or ""),
        "self": clean(a.get("self") or ""),
        "pack": clean(a.get("pack") or ""),
        "hustle": {
            "verdict": h.get("verdict", ""),
            "hook": clean(h.get("hook", "")),
            "money": h.get("money") or [],
            "first_step": clean(h.get("first_step", "")),
            "steps": h.get("steps") or [],
            "risk": clean(h.get("risk", "")),
            "asset": h.get("asset", ""),
            "assetUrl": h.get("assetUrl", ""),
            "auto": bool(h.get("auto")),
        } if h else None,
    }


def build_day(date, picks, dropped, scanned, mode, hustle_map):
    ps = [pick_payload(r, i, hustle_map) for i, r in enumerate(picks, 1)]
    seen, exc = set(), []
    for d in dropped or []:
        fn = d.get("full_name") or ""
        if not fn or fn in seen:
            continue
        seen.add(fn)
        exc.append({"full_name": fn, "reason": clean(d.get("reason") or ""),
                    "desc": clean(d.get("desc") or "")})
    return {
        "date": date,
        "scanned": scanned,
        "mode": mode or "",
        "picks": ps,
        "excluded": exc,
        "stats": {
            "count": len(ps),
            "gain": sum(x["gained"] for x in ps),
            "strong": len([x for x in ps if (x["hustle"] or {}).get("verdict") == "强"]),
            "avg_score": round(sum(x["score"] for x in ps) / len(ps), 1) if ps else 0,
        },
        "built_at": datetime.now().isoformat(timespec="seconds"),
    }


def rebuild_bundle():
    """把所有 data/days/*.json 合成一份 data.js（页面双击就能跑）。"""
    items = []
    for f in sorted(DAYS.glob("2*.json")):
        d = load(f)
        if isinstance(d, dict) and d.get("date"):
            items.append(d)
    items.sort(key=lambda x: x["date"], reverse=True)
    js = ("/* 自动生成，别手改。重新生成：python build.py */\n"
          "window.RADAR = " +
          json.dumps({"days": items, "generated_at":
                      datetime.now().isoformat(timespec="seconds")},
                     ensure_ascii=False, indent=None, separators=(",", ":")) +
          ";\n")
    (HERE / "data.js").write_text(js, encoding="utf-8")
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--from-archive", action="store_true", dest="from_archive")
    a = ap.parse_args()

    if a.from_archive:
        arc = DATA / "archive"
        n = 0
        for f in sorted(arc.glob("2*.json")):
            d = load(f)
            if not isinstance(d, dict):
                continue
            date = d.get("date") or f.stem
            picks = (d.get("daily") or {}).get("picks") or []
            if not picks:
                continue
            hm = {}
            hp = HERE / "content" / f"hustle-{date}.json"
            if hp.exists():
                hm = {x["full_name"]: x for x in (load(hp) or {}).get("items", [])}
            day = build_day(date, picks,
                            d.get("dropped") or (d.get("daily") or {}).get("dropped"),
                            d.get("scanned", 0), d.get("mode"), hm)
            dump(DAYS / f"{date}.json", day)
            n += 1
        print(f"[OK] 从档案重建 {n} 天")
    else:
        lp = load(DATA / "last_picks.json")
        if not lp:
            sys.exit("读不到 last_picks.json，先跑 radar.py run")
        date = a.date or lp.get("date") or datetime.now().strftime("%Y-%m-%d")
        hm = {}
        hp = HERE / "content" / f"hustle-{date}.json"
        if hp.exists():
            hm = {x["full_name"]: x for x in (load(hp) or {}).get("items", [])}
            print(f"[*] 副业方案：{len(hm)} 条")
        day = build_day(date, lp.get("picks") or [], lp.get("dropped"),
                        lp.get("scanned", 0), lp.get("mode"), hm)
        dump(DAYS / f"{date}.json", day)
        print(f"[OK] {date}：{len(day['picks'])} 个项目，"
              f"合计 +{day['stats']['gain']:,} star，排除 {len(day['excluded'])}")

    items = rebuild_bundle()
    print(f"[OK] data.js：共 {len(items)} 天")


if __name__ == "__main__":
    main()
