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
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 页面副标题要写「数据截至北京时间 06:00」。抓取时间在 CI 里由 TZ 决定，
# 但本地跑的时候机器时区可能是别的，所以算「截至」一律用固定的 +08:00，
# 不信任进程时区 —— 这句话是给读者看的数据新鲜度承诺，错了比不写更糟。
CST = timezone(timedelta(hours=8))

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

SITE = "https://fishseven.github.io/SideStar/"

# 「试一下」的三档前置条件。写实话比写「免费」有用：
# 这些项目本身不收费，真正拦人的是「你有没有一个 AI 客户端」。
NEED_LABEL = {"ai": "要 AI 客户端", "local": "要装到本地", "heavy": "要 GPU / API key"}
FORM_NEED = {"Agent技能": "ai", "web应用": "local", "引擎库": "local", "命令行工具": "local"}
# 引擎库是给开发者的，别因为「不是 Agent 技能」就默认成不写代码——那会让
# 「不写代码也能用」这个数字虚高，用户点进去发现要写代码就走了。
FORM_ROLES = {"Agent技能": ["写代码"], "引擎库": ["写代码"], "命令行工具": ["写代码"],
              "web应用": ["不写代码"]}

# 榜单自检的门槛。一天 10 个项目的涨星加起来低于 500，或者一半以上的项目
# 涨星是 0，都说明拿到的数据源不对（通常是 search 接口替了 trending）。
# 宁可让 workflow 红一次，也不要把一份「9 个 +0」的榜单推上线。
MIN_DAY_GAIN = 500
MAX_ZERO_RATIO = 0.5


def effort_of(minutes):
    """把上手时间压成人话。用户在手机上看，只想扫一眼「多久」。"""
    m = minutes or 0
    if m <= 10:
        return "10 分钟内", 0
    if m <= 30:
        return "半小时左右", 1
    if m <= 120:
        return "两小时内", 2
    return "半天以上", 3


def hook_of(r, p):
    """一句话说「凭什么值得看一眼」：谁，卡在哪。

    雷达的 pitch.change 是「你可以补什么」的动作（把 README 翻成中文……），
    跟 gap 字段同源。2026-12-05 的自动版把它直接当 hook，十个卡片的开头
    全变成一道作业题 —— 那是做法，不是理由。
    真正该说缺口的字段是 pitch.gap_key（「没有中文上手文档」），短、六种不重样，
    配上买家就是一句人话：
        「要用这套能力但搞不定环境的人，卡在「没有中文上手文档」。」
    """
    buyer = (p.get("buyer") or "").strip()
    key = (p.get("gap_key") or "").strip()
    if buyer and key:
        return f"{buyer}，卡在「{key}」。"
    for src in (r.get("analy") or {}, r):
        why = (src.get("why") or "").strip()
        if why:
            first = re.split(r"[。！？]", why)[0].strip()
            if first:
                return first if len(first) <= 40 else first[:38].rstrip("，、；：,;: ") + "…"
    return f"买家是{buyer}。" if buyer else ""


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
        "hook": hook_of(r, p),
        "money": money,
        "first_step": "",
        "steps": [],
        "risk": "",
        "asset": "",
        "assetUrl": "",
        "auto": True,
    }


def pick_payload(r, rank, hustle_map, ana_map=None, trial_map=None):
    """一份榜单项目 → 页面能直接渲染的扁平结构。

    内容的优先级：content/analysis-<日期>.json（人工写） > 雷达自带 analy（机翻）
    > 仓库原始 desc。analy 在合并时只保留少数字段，usage/how 这些会丢，
    所以这里必须再读一遍原始内容文件，不能只信 analy。
    """
    a = dict(r.get("analy") or {})
    for k, v in (ana_map or {}).get(r.get("full_name", ""), {}).items():
        if v:
            a[k] = v
    p = r.get("pitch") or {}
    fn = r.get("full_name", "")
    h = hustle_map.get(fn) or auto_hustle(r)

    t = (trial_map or {}).get(fn) or {}
    hours = p.get("hours") or 0
    time_min = t.get("time_min") or (10 if hours <= 1 else 30 if hours <= 2 else 120 if hours <= 3 else 240)
    form = r.get("form") or ""
    need = t.get("need") or FORM_NEED.get(form, "local")
    effort, level = effort_of(time_min)
    roles = [x for x in (t.get("roles") or []) if x] or FORM_ROLES.get(form, ["写代码"])
    how = [clean(x) for x in (a.get("how") or []) if x]
    # 没人工写「第 1 步」的日子，给一句永远成立的话，别留空——空着等于让用户自己摸。
    first = clean(t.get("first") or (how[0] if how else ""))
    if not first:
        first = "打开仓库，照 README 的 Install / Getting started 段跑第一条命令"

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
        # 新项目不够时被放宽冷却捞回来的，值是「几天前推过」。
        # 页面要标出来，不然用户以为这份榜单在偷懒复读。
        "re_pushed": int(r.get("_re_pushed") or 0),
        "score": r.get("score") or 0,
        "grade": r.get("grade") or "C",
        "form": form,
        "hours": hours,
        "risk": clean(a.get("risk") or r.get("risk") or ""),
        "suspect": clean(r.get("suspect") or ""),
        "usage": [clean(x) for x in (a.get("usage") or []) if x],
        "how": how,
        "gap": clean(a.get("gap") or p.get("change") or ""),
        "buyer": clean(a.get("buyer") or p.get("buyer") or ""),
        "why": clean(a.get("why") or ""),
        "self": clean(a.get("self") or ""),
        "pack": clean(a.get("pack") or ""),
        # ---- 试一下：这一层是给「想用的人」看的，不是给「想卖的人」看的 ----
        "try": {
            "minutes": time_min,
            "effort": effort,
            "level": level,
            "need": need,
            "needLabel": NEED_LABEL[need],
            "where": clean(t.get("where") or "") or ("在你的 AI 客户端里" if need == "ai" else "在本地"),
            "why": clean(t.get("why_try") or ""),
            "first": first,
            "note": clean(t.get("note") or ""),
            "caution": bool(t.get("caution")),
            "roles": roles,
            "link": t.get("link") or r.get("url") or f"https://github.com/{fn}",
        },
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


def build_day(date, picks, dropped, scanned, mode, hustle_map, ana_map=None, trial_map=None):
    ps = [pick_payload(r, i, hustle_map, ana_map, trial_map) for i, r in enumerate(picks, 1)]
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
            # 新增的三个数：回答「我现在能不能用」，而不是「我能不能靠它赚钱」
            "quick": len([x for x in ps if x["try"]["level"] == 0 and not x["try"]["caution"]]),
            "nocode": len([x for x in ps if "不写代码" in x["try"]["roles"]]),
            "noinstall": len([x for x in ps if x["try"]["need"] == "ai"]),
        },
        "built_at": datetime.now().isoformat(timespec="seconds"),
        # 副标题上的「数据截至北京时间 HH:MM」。用真实的抓取+构建时刻，
        # 而不是写死 06:00 —— 补跑（09:00 那趟）或者手动重跑时，
        # 读者看到的时间才是对的。
        "asof": datetime.now(CST).strftime("%H:%M"),
    }


def content_map(date, prefix):
    """读 content/<prefix>-<日期>.json，返回 {full_name: 条目}。没有就返回空。"""
    p = HERE / "content" / f"{prefix}-{date}.json"
    if not p.exists():
        return {}
    return {x["full_name"]: x for x in (load(p) or {}).get("items", []) if x.get("full_name")}


def rebuild_bundle():
    """把所有 data/days/*.json 合成一份 data.js（页面双击就能跑）。"""
    items = []
    for f in sorted(DAYS.glob("2*.json")):
        d = load(f)
        if isinstance(d, dict) and d.get("date"):
            items.append(d)
    items.sort(key=lambda x: x["date"], reverse=True)
    res = load(HERE / "content" / "free-resources.json", {}) or {}
    js = ("/* 自动生成，别手改。重新生成：python build.py */\n"
          "window.RADAR = " +
          json.dumps({"days": items, "res": res, "site": SITE,
                      "generated_at": datetime.now().isoformat(timespec="seconds")},
                     ensure_ascii=False, indent=None, separators=(",", ":")) +
          ";\n")
    (HERE / "data.js").write_text(js, encoding="utf-8")
    write_feed(items)
    stamp_datajs(items)
    return items


def stamp_datajs(items):
    """给 index.html 里的 data.js 引用换上版本号。

    GitHub Pages 给静态文件的 Cache-Control 是 max-age=600，浏览器会自己存
    十分钟。早上 06:00 出刊后有人打开，很可能拿到昨晚那份 —— 页面看着正常，
    只是少了今天这一期，人根本不会想到去强制刷新。

    版本号用最新一期日期，出刊时变一次，浏览器就必须重新取。
    只改这一行，index.html 其余部分仍然是手写的。
    """
    latest = (items[0]["date"] if items else "").replace("-", "")
    if not latest:
        return
    html = HERE / "index.html"
    s = html.read_text(encoding="utf-8")
    new = re.sub(r'src="data\.js(\?v=[0-9A-Za-z]+)?"', f'src="data.js?v={latest}"', s)
    if new != s:
        html.write_text(new, encoding="utf-8")


def write_feed(items):
    """RSS —— 让人能订阅，不用天天想起来手动打开。这是留存，不是锦上添花。"""
    from xml.sax.saxutils import escape

    def rfc822(date_str):
        return f"{date_str}T06:00:00+08:00"

    rows = []
    for d in items[:20]:
        ps = d.get("picks") or []
        if not ps:
            continue
        top = " · ".join(x["name"] for x in ps[:3])
        quick = d.get("stats", {}).get("quick", 0)
        desc = (f"今日 {len(ps)} 个项目，合计 +{d['stats']['gain']:,} star，"
                f"其中 {quick} 个 10 分钟内能试。头部：{top}。")
        rows.append(
            "    <item>\n"
            f"      <title>{escape(d['date'] + ' · ' + top)}</title>\n"
            f"      <link>{SITE}</link>\n"
            f"      <guid isPermaLink=\"false\">sidestar-{d['date']}</guid>\n"
            f"      <pubDate>{rfc822(d['date'])}</pubDate>\n"
            f"      <description>{escape(desc)}</description>\n"
            "    </item>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
           '  <channel>\n'
           '    <title>GitHub 涨星雷达 · 每日试用清单</title>\n'
           f'    <link>{SITE}</link>\n'
           '    <description>每天 10 个 GitHub 新项目，哪些你现在就能用上</description>\n'
           '    <language>zh-CN</language>\n'
           f'    <atom:link href="{SITE}feed.xml" rel="self" type="application/rss+xml"/>\n'
           + ("\n".join(rows) + "\n" if rows else "")
           + '  </channel>\n</rss>\n')
    (HERE / "feed.xml").write_text(xml, encoding="utf-8")


def low_gain_reason(day):
    """判断今天这份榜单是不是「跑成功了，但抓歪了」。

    2026-12-05 踩过一次，值得记下来：GitHub 的定时任务被推迟了将近 8 小时，
    爬起来时 trending 还是昨天那一批，10 个项目全撞在 7 天冷却里，被 search_new
    补了位 —— 而 search 接口不带涨星字段。于是 10 个卡里 9 个写着 +0，
    页面顶部一行「今天涨星 28」，新用户点进来只会以为这站坏了。

    workflow 全绿、页面正常发布，这种坏只有人肉看才发现，所以要让机器自己拦。
    """
    picks = day.get("picks") or []
    if not picks:
        return "今天一个项目都没有"
    total = (day.get("stats") or {}).get("gain", 0)
    if total < MIN_DAY_GAIN:
        return f"涨星合计只有 +{total:,}（低于 {MIN_DAY_GAIN:,}）"
    zero = sum(1 for p in picks if not (p.get("gained") or 0))
    if zero / len(picks) > MAX_ZERO_RATIO:
        return f"{zero}/{len(picks)} 个项目涨星为 0，超过一半"
    return ""


def source_mix(picks):
    """当天榜单的来源构成。

    这是排查「榜单为什么全是 +0」最直接的一行：trending 来的项目才带
    今日涨星，search_new 来的只带星数不带涨星。12-05 那天是 trending 1 个 +
    search_new 9 个，所以十个卡里九个写着 +0。
    比「与上期重合率」有用 —— 那种指标遇到「整批被换成没见过的项目」反而显示 0%，
    看起来还挺新鲜。
    """
    mix = {}
    for p in picks or []:
        k = p.get("source") or "未知"
        mix[k] = mix.get(k, 0) + 1
    return mix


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
                            d.get("scanned", 0), d.get("mode"), hm,
                            content_map(date, "analysis"), content_map(date, "trial"))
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
        am = content_map(date, "analysis")
        tm = content_map(date, "trial")
        if am:
            print(f"[*] 中文内容：{len(am)} 条（含能干什么 / 怎么用）")
        if tm:
            print(f"[*] 试用信息：{len(tm)} 条（人工写的「多久能试出来」）")
        day = build_day(date, lp.get("picks") or [], lp.get("dropped"),
                        lp.get("scanned", 0), lp.get("mode"), hm, am, tm)
        bad = low_gain_reason(day)
        if bad and not os.environ.get("RADAR_ALLOW_LOW_GAIN"):
            print(f"[!] {date} 榜单自检没过：{bad}", file=sys.stderr)
            print("[!] 数据源大概率退化了，已停止发布（没写 data/，也没 rebuild）。",
                  file=sys.stderr)
            print("[!] 确认这份数据就是要发，设 RADAR_ALLOW_LOW_GAIN=1 再跑一次。",
                  file=sys.stderr)
            sys.exit(2)
        if bad:
            print(f"[!] 榜单自检没过但已放行：{bad}")
        dump(DAYS / f"{date}.json", day)
        mix = source_mix(lp.get("picks"))
        if mix:
            print("[*] 来源构成：" + "、".join(f"{k} {v}" for k, v in sorted(mix.items())))
            n = len(lp.get("picks") or [])
            if mix.get("trending", 0) * 2 < n:
                print("[!] 半数以上不是 trending 来的 —— 这些项目没有真实涨星，"
                      "多半是定时任务跑晚了")
        print(f"[OK] {date}：{len(day['picks'])} 个项目，"
              f"合计 +{day['stats']['gain']:,} star，排除 {len(day['excluded'])}，"
              f"10 分钟内可试 {day['stats']['quick']} 个")

    items = rebuild_bundle()
    print(f"[OK] data.js：共 {len(items)} 天")


if __name__ == "__main__":
    main()
