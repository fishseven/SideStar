# SideStar · GitHub 涨星雷达

每天早上 9 点自动抓取前一天 GitHub 新增 star 最多的 10 个**个人项目**（剔掉官方、基金会、大厂、高校仓库和纯清单合集），
排成一份可回看的榜，并判断其中哪些能做成副业。

- 榜单一：涨星榜（原文 / 直译 / 说人话 / 能干什么 / 差哪一步就能卖 / 卖给谁）
- 榜单二：副业方案（变现口径、报价、第一步、7 天路径）
- 榜单三：历史存档，按日期回看，一天一份

## 目录

```
index.html              主页面（单文件，无外部依赖）
data.js                 所有日期的数据，由 build.py 生成，别手改
data/days/*.json        每天一份的原始数据
content/                人工精修内容（可选）：analysis-<日期>.json / hustle-<日期>.json
build.py                把 last_picks.json + content 拼成 data.js
tools/radar/            抓取与评分引擎（vendored，不依赖本机环境）
  scripts/              radar.py 主入口
  templates/            报告模板
  data/                 last_picks.json、archive/、seen.json（冷却记账）
.github/workflows/daily.yml   每天 01:00 UTC 自动跑
```

## 部署

1. 建一个 **public** 仓库（GitHub Pages 免费版要求公开），把本目录推上去。
2. 仓库 `Settings → Secrets and variables → Actions` 新建 secret：
   - 名字 `RADAR_GH_TOKEN`
   - 值填一个 GitHub classic token（scope 不需要任何勾选，读公开仓库就够了）
   - 它用来把 API 限额从 60 次/小时提到 5000 次/小时，并顺带提速。
3. `Settings → Pages`：Source 选 `Deploy from a branch`，分支 `main`，目录 `/ (root)`。
4. `Actions` 里手动点一次 `每日涨星雷达 → Run workflow`，确认能跑通、页面能更新。

## 每天发生什么

`cron: 0 1 * * *`（UTC）＝ 北京时间 09:00：

1. `radar.py run --top 10` 抓取、打分、按涨星排序，写 `tools/radar/data/last_picks.json`
2. `build.py` 把它拼成 `data/days/<日期>.json` 并重生成 `data.js`
3. bot 提交推送，Pages 自动重新发布

## 关于文案质量

自动化只做**规则翻译兜底**：直译能读，副业层由评分反推（页面上标「自动版」，报价一栏不编数字）。

想要每期都是人工精修的水平，就在本地补两份文件，再重建：

```bash
# 1. 按 last_picks.json 里 10 个项目，写 content/analysis-<日期>.json 和 hustle-<日期>.json
# 2. 合并进榜单
cd tools/radar && python scripts/radar.py analyze --file ../../content/analysis-<日期>.json
# 3. 重建页面数据
cd ../.. && python build.py
# 4. 提交
git add -A && git commit -m "polish: <日期>" && git push
```

## 两个已知的坑

- **定时不准时**：GitHub 的 cron 高峰期会延迟几分钟到半小时，跨零点附近尤其明显。要精确到分钟得换成外部调度（如 Vercel Cron）。
- **60 天没提交会被暂停**：GitHub 会停掉长期无活动的仓库的定时任务，到时候在 Actions 页面点一下 Enable 即可（这个仓库每天自动提交，正常情况下不会触发）。
- **同一天重跑会换榜**：冷却机制会把当天已推过的项目挡掉，替补进来的往往是刚起步的弱项目。要刷新数字又不想换榜，先备份 `tools/radar/data/last_picks.json`，跑完再还原。

## 许可与免责

抓取的数据来自 GitHub 公开 API，仅作学习与选品参考。
副业建议不构成任何收益承诺；涉及付费墙绕过、去审查、金融荐股类项目一律不收。
