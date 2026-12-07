# SideStar · GitHub 涨星雷达

每天早上抓取前一天 GitHub 新增 star 最多的 10 个**个人项目**（剔掉官方、基金会、大厂、高校仓库和纯清单合集），
排成一份能回看的榜，并且**回答一个问题：这些项目里，哪个你现在就能用上。**

不是「哪个能拿去赚钱」——那是上一版。这一版赌的是：**先让人真的用起来，比先教人赚钱更能留住人。**

- **榜单**：每张卡片给「多久能试出来 / 要不要装环境 / 第 1 步做什么」，再展开是能干什么、怎么装、要注意什么
- **清单**：点 ☆ 收藏，攒成自己的试用待办，存本地浏览器，可一键复制
- **免费**：常驻的免费资源页（免费额度、在线直接试、开源替代、免费素材），不随日期变
- **历史**：按日期回看，一天一份

## 目录

```
index.html              主页面（单文件，无外部依赖）
data.js                 所有日期的数据 + 免费资源，由 build.py 生成，别手改
data/days/*.json        每天一份的原始数据
content/
  analysis-<日期>.json   人工中文内容（直译 / 说人话 / 能干什么 / 怎么装）
  trial-<日期>.json      人工试用信息（多久能试、要什么前置、适合谁）
  hustle-<日期>.json     变现方案（可选，页面上是次要信息）
  free-resources.json    「免费」页的常驻内容
feed.xml                RSS，build.py 生成
build.py                把 last_picks.json + content 拼成 data.js
make_share.py           生成小红书内容包（封面图 + 文案 + 手机页）
share/                  上面那条的产物，随 Pages 上线
tools/radar/            抓取与评分引擎（vendored，不依赖本机环境）
  scripts/              radar.py 主入口
  templates/            报告模板
  data/                 last_picks.json、archive/、seen.json（冷却记账）
.github/workflows/daily.yml   每天 22,1,4,7,10 UTC 五档触发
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

`cron: 0 22,1,4,7,10 * * *`（UTC）＝ 北京 06:00 起，每 3 小时一档，一直到 18:00。
第一档成功出刊后，后面几档看到当天已有数据就跳过（只花二十几秒）：

1. `radar.py run --top 10` 抓取、打分、按涨星排序，写 `tools/radar/data/last_picks.json`
2. `build.py` 把它拼成 `data/days/<日期>.json`，重生成 `data.js` 和 `feed.xml`
3. `make_share.py` 顺手做一份小红书内容包，落到 `share/`
4. bot 提交推送，Pages 自动重新发布

## 小红书内容包

小红书没有面向个人开发者的发布接口（官方开放平台只对企业主体开放，且不提供发笔记能力），
市面上所有「自动发布」都是浏览器自动化 —— 而 Actions 跑在境外机房 IP 上，登录账号几乎必然被判异地设备。
所以这条链路只做到「发布前一步」：

```
share/<日期>.png    1080x1440 封面图（3:4，小红书最佳比例）
share/<日期>.txt    标题 + 正文 + 话题标签，复制粘贴即可
share/index.html    手机打开：长按存图、点一下复制文案
```

在手机上打开 `https://fishseven.github.io/SideStar/share/`，两步发完。
图上和文案里都不放链接、联系方式、公众号名 —— 那些在小红书是明确的导流处理项。

由于雷达给的项目简介是机翻的（「Don't re 写作它在 Rust」这种），文案不写简介，
只写三件人话能说清的事：什么形态、要花多久试、第 1 步做什么。

## 访问统计

GitHub Pages **不提供访问日志**：仓库 Insights 里的 Traffic 统计的是 `github.com/owner/repo`
这个仓库页面，跟 Pages 站点是两回事。所以站点活跃度只能前端埋点。

当前接的是百度统计。`tongji.baidu.com` 添加站点（域名填 `fishseven.github.io`），
复制它给的代码里 `hm.js?` 后面那串 ID，填进 `index.html` 底部 `var ID = ""` 即可，其余不用改。

- 本地 `file://` 打开不上报，避免调试时污染数据
- 脚本异步加载，加载失败（被墙、服务挂了）不影响页面
- 数据在百度统计后台看：实时访客、趋势、来源、地域、页面路径

## 三种「试用信息」从哪来

| 来源 | 什么时候用 | 效果 |
|---|---|---|
| `content/trial-<日期>.json` | 有人工补过 | 时间、前置条件、第 1 步都是准的 |
| `content/analysis-<日期>.json` 的 `how` | 有中文内容但没写试用信息 | 第 1 步直接取安装步骤的第一条 |
| 自动兜底 | 无人介入的自动跑 | 工时反推耗时，形态反推「要不要装环境」，第 1 步给一句通用指引 |

自动兜底那一档，页面会少「为什么值得试」这句话，卡片也标着「自动版」——**承认是机器判的，不要假装成人工分析。**

## 补一期人工内容

```bash
# 1. 按 tools/radar/data/last_picks.json 里的 10 个项目，写
#    content/analysis-<日期>.json（zh/plain/usage/how/gap）
#    content/trial-<日期>.json（time_min/need/roles/where/why_try/note）
# 2. 重建（build.py 会直接读这两份，不依赖 radar 的 analyze 合并）
cd tools/radar && python scripts/radar.py analyze --file ../../content/analysis-<日期>.json
cd ../.. && python build.py
# 3. 提交流程：开分支 → 合并，不要直接改 main
git checkout -b feat/<主题> && git add -A && git commit -m "<主题>"
git checkout main && git merge --no-ff feat/<主题> && git push
```

## 已知的坑

- **定时不准时，而且不是「几分钟」**：这个仓库实测被拖过 7h50m、5h07m、7h36m，12-07 更是一档都没触发。
  GitHub 的 scheduled workflow 会被延迟甚至直接丢弃。所以 cron 排了五档兜底，
  保证「当天一定有数据」，但不保证几点。要精确到点只能换外部调度器（Cloudflare Worker cron 之类）。
- **60 天没提交会被暂停**：GitHub 会停掉长期无活动仓库的定时任务，去 Actions 页面点 Enable 即可（这个仓库每天自动提交，正常不会触发）。
- **同一天重跑会换榜**：冷却机制会把当天已推过的项目挡掉，替补进来的往往是刚起步的弱项目。工作流默认挡掉同日重跑，要重跑必须勾 `force`。
- **`radar.py analyze` 只合并部分字段**：`usage` / `how` 会被丢掉。`build.py` 因此额外直读 `content/analysis-*.json`，别把这段删了。

## 许可与免责

抓取的数据来自 GitHub 公开 API，仅作学习与选品参考。
页面上的免费额度信息以各家官网为准，这里刻意不写死数字。涉及付费墙绕过、去审查、金融荐股类项目一律不收。
