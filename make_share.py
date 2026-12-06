# -*- coding: utf-8 -*-
"""每天跑完，顺手做一份「一分钟就能发出去」的小红书内容包。

为什么不直接自动发：小红书没有面向个人开发者的发布接口，官方开放平台只对企业
主体开放、且不提供发笔记能力。市面上所有「自动发布」都是浏览器自动化，本质是
拿账号赌风控 —— 而 GitHub Actions 跑在境外机房 IP 上，登录你的账号几乎必然被
判异地设备。所以这里只做前一步：把图和文案做到「保存图片 → 粘贴 → 发送」三步。

产出都在 share/ 下，跟着 Pages 一起上线：
  <date>.png    1080x1440 封面图（3:4，小红书最佳比例）
  <date>.txt    标题 + 正文 + 话题，复制粘贴即可
  index.html    手机上打开就能长存图、点一下复制文案

一条内容取舍：雷达给的项目简介是机翻的（「Don't re 写作它在 Rust」这种），
贴到小红书上等于自曝是机器生成。所以这里不写简介，只写三件人话能说清的事：
是什么形态、要花多久试、第 1 步做什么。

用法：
  python make_share.py              # 最新一期
  python make_share.py --date 2026-12-06
  python make_share.py --no-image   # 只出文案（没装 Chrome 的机器）
"""
import argparse
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAYS_DIR = HERE / "data" / "days"
SHARE = HERE / "share"

W, H = 1080, 1440          # 小红书竖版 3:4
PAD = 64

# 文案里不出现链接、联系方式、公众号名 —— 这些在小红书是明确的导流处理项。
TAGS = "#AI工具 #GitHub #效率工具 #独立开发 #AI"

# plain 字段的前半句是「形态」，只有几种，且是这套雷达里唯一通顺的中文。
# 后半句「它干的事是：…」是机翻，不用。
# 五种句式要全给映射，漏一种就会走到下面的截断兜底，
# 图上出现「这是一个要在黑框里敲命令才动起来的工具…」这种带省略号的半句话。
FORM_TXT = [
    ("一堆已经写好的能力", "一套现成能力，只缺个界面"),
    ("打开网页就能用的", "网页工具，打开就能用"),
    ("写给 AI 的操作手册", "给 AI 的操作手册"),
    ("要在黑框里敲命令", "命令行工具，得敲命令"),
    ("一套现成的模板", "现成模板，换内容就能发"),
]


# ---------------------------------------------------------------- 数据

def load_day(date=None):
    files = sorted(DAYS_DIR.glob("2*.json"))
    if not files:
        return None
    f = DAYS_DIR / f"{date}.json" if date else files[-1]
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def cut(s, n):
    """截到 n 个字（英文按半个字宽算），尽量断在标点处。"""
    s = (s or "").strip()
    if not s:
        return ""
    width, out = 0.0, []
    for ch in s:
        width += 0.55 if ord(ch) < 128 else 1.0
        if width > n:
            return "".join(out).rstrip("，。、；：,.;: ") + "…"
        out.append(ch)
    return s


def form_line(p):
    """这东西是什么形态。不碰机翻，只说人话。"""
    pl = p.get("plain") or ""
    for key, txt in FORM_TXT:
        if key in pl:
            return txt
    return cut(pl.split("。")[0].replace("说白了，", ""), 20) if pl else ""


def first_step(p):
    t = p.get("try") or {}
    return cut((t.get("first") or "").strip(), 30)


# ---------------------------------------------------------------- 文案

def make_title(day):
    s = day.get("stats") or {}
    n = s.get("count") or len(day.get("picks") or [])
    q = s.get("quick") or 0
    # 小红书标题上限 20 字，这两句分别 18 / 19
    if q:
        return f"今天涨最快的 {n} 个项目，{q} 个能直接用"
    return f"今天涨最快的 {n} 个项目，哪个你能用上"


def make_body(day):
    ps = day.get("picks") or []
    s = day.get("stats") or {}
    q, nocode = s.get("quick") or 0, s.get("nocode") or 0
    lines = ["每天把 GitHub 涨星榜翻一遍，只挑我自己愿意上手试的。", ""]
    if q:
        lines.append(f"今天 {len(ps)} 个里，{q} 个 10 分钟内能试，{nocode} 个不写代码也能用。")
    else:
        lines.append(f"今天 {len(ps)} 个里，{nocode} 个不写代码也能用，其余都得装环境。")
    lines.append("")
    for p in ps[:3]:
        t = p.get("try") or {}
        g = p.get("gained") or 0
        head = f"{p.get('rank'):02d} {p.get('name')}" + (f"　+{g:,} star" if g else "")
        lines.append(head)
        fl = form_line(p)
        # 「网页工具，打开就能用」配「要装到本地」是自相矛盾的，
        # 读者第一反应是这篇没校对。这种组合干脆不写前置条件。
        need = "" if "打开就能用" in fl else (t.get("needLabel") or "")
        meta = " · ".join(x for x in (fl, t.get("effort"), need) if x)
        lines.append(meta)
        st = first_step(p)
        if st:
            lines.append(f"第 1 步：{st}")
        lines.append("")
    lines.append("挑一个今天就能试的，明天接着翻。")
    lines.append("")
    lines.append(TAGS)
    return "\n".join(lines)


def make_pack(day):
    return f"{make_title(day)}\n\n{make_body(day)}\n"


# ---------------------------------------------------------------- 封面图

def cover_html(day):
    ps = (day.get("picks") or [])[:3]
    s = day.get("stats") or {}
    n = s.get("count") or len(day.get("picks") or [])
    q, nocode = s.get("quick") or 0, s.get("nocode") or 0
    asof = day.get("asof") or "06:00"
    e = html.escape

    rows = []
    for p in ps:
        t = p.get("try") or {}
        lvl = t.get("level") or 0
        tag_cls = "fast" if lvl == 0 else "mid" if lvl == 1 else "slow"
        g = p.get("gained") or 0
        st = first_step(p)
        fl = form_line(p)
        need = "" if "打开就能用" in fl else (t.get("needLabel") or "")
        need_tag = f'<span class="tag">{e(need)}</span>' if need else ""
        rows.append(f"""
      <div class="row">
        <div class="num">{p.get('rank'):02d}</div>
        <div class="main">
          <div class="nm">{e(p.get('name') or '')}</div>
          <div class="repo">{e(p.get('full_name') or '')}</div>
          <div class="what">{e(fl)}</div>
          <div class="tags">
            <span class="tag {tag_cls}">{e(t.get('effort') or '')}</span>{need_tag}
          </div>
          {f'<div class="step">第 1 步：{e(st)}</div>' if st else ''}
        </div>
        <div class="gain">+{g:,}<span>star</span></div>
      </div>""")

    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
  *{{margin:0;padding:0;box-sizing:border-box}}
  html,body{{width:{W}px;height:{H}px;overflow:hidden}}
  body{{
    background:#0b0d10;color:#e8edf3;padding:{PAD}px;
    display:flex;flex-direction:column;
    font-family:"PingFang SC","Hiragino Sans GB","Noto Sans CJK SC","Noto Sans SC","Source Han Sans SC","Microsoft YaHei",sans-serif;
    -webkit-font-smoothing:antialiased;
  }}
  .top{{display:flex;justify-content:space-between;align-items:baseline;
    font-size:22px;color:#8b98a8}}
  .top b{{color:#3ddc84;font-weight:700;letter-spacing:2px;font-size:21px}}
  h1{{font-size:52px;line-height:1.3;margin-top:26px;font-weight:800;letter-spacing:-.5px}}
  h1 em{{font-style:normal;color:#3ddc84}}
  .sub{{margin-top:14px;font-size:23px;color:#7d8a99}}
  .rows{{flex:1;display:flex;flex-direction:column;justify-content:space-between;
    gap:18px;margin-top:30px;min-height:0}}
  .row{{display:flex;gap:24px;align-items:flex-start;
    background:#131820;border:1px solid #1e2733;border-radius:20px;padding:24px 28px}}
  .num{{font-size:30px;font-weight:800;color:#3a4552;line-height:1;padding-top:4px;width:48px}}
  .main{{flex:1;min-width:0}}
  .nm{{font-size:34px;font-weight:700;letter-spacing:-.3px;line-height:1.2}}
  .repo{{font-size:19px;color:#6b7888;margin-top:6px;
    font-family:ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}}
  .what{{font-size:23px;color:#c3ccd8;margin-top:12px;line-height:1.4}}
  .tags{{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}}
  .tag{{font-size:18px;color:#8b98a8;border:1px solid #2a3542;border-radius:999px;padding:4px 14px}}
  .tag.fast{{color:#0b0d10;background:#3ddc84;border-color:#3ddc84;font-weight:700}}
  .tag.mid{{color:#f0b429;border-color:#4a3a14}}
  .step{{font-size:19px;color:#7d8a99;margin-top:10px;overflow-wrap:anywhere}}
  .gain{{font-size:31px;font-weight:800;color:#3ddc84;text-align:right;line-height:1.1;
    font-variant-numeric:tabular-nums;white-space:nowrap}}
  .gain span{{display:block;font-size:15px;color:#5c6876;font-weight:500;margin-top:4px}}
  .foot{{border-top:1px solid #1e2733;padding-top:26px;margin-top:26px;
    display:flex;justify-content:space-between;align-items:flex-end}}
  .kpis{{display:flex;gap:40px}}
  .kpi{{font-size:20px;color:#7d8a99}}
  .kpi b{{display:block;font-size:40px;color:#e8edf3;font-weight:800;margin-bottom:4px;
    font-variant-numeric:tabular-nums}}
  .kpi b i{{font-style:normal;font-size:20px;color:#7d8a99;font-weight:500;margin-left:4px}}
  .sign{{font-size:19px;color:#4f5a67;text-align:right;line-height:1.6}}
</style></head><body>
  <div class="top"><b>GITHUB 涨星雷达</b><span>{e(day.get('date') or '')} · 数据截至 {e(asof)}</span></div>
  <h1>今天涨得最快的 {n} 个新项目，<br><em>哪个你现在就能用上</em></h1>
  <div class="sub">只翻当天真在涨的，只挑能自己上手试的。</div>
  <div class="rows">{''.join(rows)}</div>
  <div class="foot">
    <div class="kpis">
      <div class="kpi"><b>{q}<i>个</i></b>10 分钟内能试</div>
      <div class="kpi"><b>{nocode}<i>个</i></b>不写代码也能用</div>
    </div>
    <div class="sign">翻了 {day.get('scanned') or 0:,} 个仓库，挑出这 {n} 个</div>
  </div>
</body></html>"""


def find_chrome():
    cands = [os.environ.get("CHROME_BIN"),
             "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    for c in cands:
        if not c:
            continue
        p = shutil.which(c) or (c if Path(c).exists() else None)
        if p:
            return p
    return None


def shot(day, out_png):
    chrome = find_chrome()
    if not chrome:
        print("[!] 没找到 Chrome，跳过封面图（文案照常生成）")
        return False
    tmp = SHARE / ".cover.html"
    tmp.write_text(cover_html(day), encoding="utf-8")
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
           "--force-device-scale-factor=1", "--virtual-time-budget=1500",
           f"--window-size={W},{H}", f"--screenshot={out_png}", tmp.as_uri()]
    ok = False
    try:
        subprocess.run(cmd, check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ok = out_png.exists() and out_png.stat().st_size > 8000
    except Exception as ex:
        print(f"[!] 截图失败：{type(ex).__name__}，跳过封面图")
    finally:
        tmp.unlink(missing_ok=True)
    print(f"[{'OK' if ok else '!'}] 封面图 {out_png.name}"
          f" {out_png.stat().st_size if out_png.exists() else 0} 字节")
    return ok


# ---------------------------------------------------------------- 手机页

def page_html(date, dates, has_img, text):
    e = html.escape
    hist = "".join(
        f'<a class="h{" cur" if d == date else ""}" href="#{e(d)}">{e(d)}</a>'
        for d in dates[:7])
    img = (f'<img class="shot" src="{e(date)}.png" alt="{e(date)} 榜单">'
           if has_img else '<div class="noimg">这一期没生成封面图</div>')
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(date)} 小红书内容包</title>
<style>
  :root{{--bg:#0b0d10;--card:#131820;--line:#1e2733;--txt:#e8edf3;--dim:#8b98a8;--acc:#3ddc84}}
  *{{box-sizing:border-box}}
  body{{margin:0 auto;background:var(--bg);color:var(--txt);max-width:560px;
    font:15px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
    padding:20px 16px 60px}}
  h1{{font-size:19px;margin:0 0 4px}}
  .meta{{color:var(--dim);font-size:13px;margin-bottom:14px}}
  .shot{{width:100%;border-radius:14px;border:1px solid var(--line);display:block}}
  .noimg{{padding:40px;text-align:center;color:var(--dim);border:1px dashed var(--line);border-radius:14px}}
  .tip{{color:var(--dim);font-size:12.5px;margin:10px 0 22px;text-align:center}}
  h2{{font-size:14px;color:var(--dim);font-weight:600;margin:22px 0 8px;letter-spacing:.4px}}
  .txt{{background:var(--card);border:1px solid var(--line);border-radius:12px;
    padding:14px;white-space:pre-wrap;font-size:14px;line-height:1.75;
    max-height:340px;overflow:auto;-webkit-user-select:text;user-select:text}}
  button{{width:100%;margin-top:10px;padding:13px;border-radius:12px;border:none;
    background:var(--acc);color:#07110b;font-size:16px;font-weight:700;
    font-family:inherit;cursor:pointer;transition:opacity .15s}}
  button:active{{opacity:.8}}
  .hist{{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}}
  .hist a{{color:var(--dim);text-decoration:none;font-size:13px;padding:6px 11px;
    border:1px solid var(--line);border-radius:999px}}
  .hist a.cur{{color:#07110b;background:var(--acc);border-color:var(--acc);font-weight:700}}
</style></head><body>
  <h1>小红书内容包</h1>
  <div class="meta">{e(date)}　长按图片保存 → 复制文案 → 贴上就能发</div>
  {img}
  <div class="tip">图是 1080×1440（3:4），手机里长按可直接存</div>
  <h2>文案</h2>
  <div class="txt" id="txt">{e(text)}</div>
  <button id="copy">复制文案</button>
  <h2>近 7 期</h2>
  <div class="hist">{hist}</div>
<script>
  var txt = document.getElementById('txt').innerText;
  document.getElementById('copy').onclick = async function () {{
    var b = this, old = b.textContent;
    try {{ await navigator.clipboard.writeText(txt); }}
    catch (e) {{
      var ta = document.createElement('textarea');
      ta.value = txt; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      document.execCommand('copy'); ta.remove();
    }}
    b.textContent = '已复制，去小红书粘贴';
    setTimeout(function () {{ b.textContent = old; }}, 1800);
  }};
</script>
</body></html>"""


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--no-image", action="store_true")
    args = ap.parse_args()

    day = load_day(args.date)
    if not day:
        print("[!] 没找到当天数据，先跑 build.py")
        return 1
    SHARE.mkdir(exist_ok=True)
    date = day["date"]

    pack = make_pack(day)
    (SHARE / f"{date}.txt").write_text(pack, encoding="utf-8")
    has_img = False if args.no_image else shot(day, SHARE / f"{date}.png")

    dates = sorted((f.stem for f in SHARE.glob("2*.txt")), reverse=True)
    (SHARE / "index.html").write_text(page_html(date, dates, has_img, pack),
                                      encoding="utf-8")
    print(f"[OK] {date}：标题「{make_title(day)}」，正文 {len(make_body(day))} 字，"
          f"图 {'有' if has_img else '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
