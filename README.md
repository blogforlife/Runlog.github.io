# Runlog · 跑步记录博客

一个用 Hugo + [hugo-theme-stack](https://github.com/CaiJimmy/hugo-theme-stack) 搭起来的个人跑步日志站：
每条记录带距离、配速、心率、爬升、步频等数据，首页和统计页自动汇总跑量。

- 线上地址：<https://blogforlife.github.io/Runlog.github.io/>
- 仓库：<https://github.com/blogforlife/Runlog.github.io>
- 发布方式：GitHub Actions 构建 + GitHub Pages 托管（推 `main` 即上线）

## 目录结构

```
.
├── hugo.toml                      # 站点配置（标题、菜单、侧栏、日期格式、永久链接）
├── content/
│   ├── _index.md                  # 首页
│   ├── running/                   # 跑步记录（相当于文章区）
│   │   └── <日期>-<类型>/index.md
│   ├── categories/                # 训练类型（带颜色）
│   │   └── 轻松跑|恢复跑|节奏跑|间歇跑|长距离|越野跑|比赛日/
│   └── page/
│       ├── stats/index.md         # 跑量统计（layout: stats）
│       ├── about/index.md         # 关于
│       ├── archives/index.md      # 归档
│       └── search/index.md        # 搜索
├── layouts/                       # 覆盖主题的模板
│   ├── _partials/run/parse.html   # 把 front matter 算成配速/时长
│   ├── _partials/run/card.html    # 单条记录顶部的数据卡
│   ├── _partials/run/inline.html  # 列表里的紧凑数据行
│   ├── _partials/article/components/{content,details}.html
│   ├── _partials/article-list/compact.html
│   ├── _partials/head/custom.html # 引入 assets/css/run.css
│   └── page/stats.html            # 跑量统计页
├── assets/
│   ├── css/run.css                # 数据卡 / 统计页样式（含暗色适配）
│   ├── icons/{run,chart}.svg      # 侧栏图标
│   └── img/avatar.png
├── scripts/new_run.py             # 新建一条记录的脚手架
└── themes/hugo-theme-stack/       # 主题（git submodule，v4.0.4）
```

## 写一条新记录

```bash
python scripts/new_run.py -t easy -d 10.02 -D 58:20 --hr 134 --max-hr 149 \
    --elevation 30 --cadence 178 --rpe 4 -w "小雨 6℃" -r "小区外环" -s 飞马41
```

参数说明（`-t`、`-d`、`-D` 必填）：

| 参数 | 含义 | 示例 |
| --- | --- | --- |
| `-t / --type` | 训练类型，决定分类与默认标题 | `easy` `recovery` `tempo` `interval` `long` `trail` `race` |
| `-d / --distance` | 距离 km | `10.02` |
| `-D / --duration` | 用时（`分:秒` 或 `时:分:秒`） | `58:20`、`1:58:40` |
| `--hr / --max-hr` | 平均 / 最高心率 | `134` / `149` |
| `--elevation` | 累计爬升 m | `30` |
| `--cadence` | 平均步频 | `178` |
| `--rpe` | 主观强度 1–10 | `4` |
| `-w / --weather` | 天气 | `小雨 6℃` |
| `-r / --route` | 路线 | `小区外环` |
| `-s / --shoes` | 跑鞋 | `飞马41` |
| `--tags` | 标签，逗号分隔 | `有氧,晨跑` |
| `--title / --desc` | 自定义标题 / 摘要 | |
| `--date / --time` | 训练日期、出发时间 | `2026-12-10` / `07:30` |
| `--list-types` | 列出可用类型 | |
| `--dry-run` | 只打印不写文件 | |
| `--force` | 覆盖已存在的同名文件 | |

生成后编辑 `content/running/<目录>/index.md` 的正文即可。也可以照抄一条已有记录手写，
**注意 `date` 必须带时区**（`2026-12-10T07:30:00+08:00`），否则 Hugo 会报
`the "date" front matter field is not a parsable date`。

### front matter 字段

```yaml
---
title: 小雨里的 10 公里有氧跑
description: 一句话摘要，会显示在列表和卡片上
date: 2026-12-10T07:30:00+08:00
slug: 2026-12-10-easy-rain-10k      # 决定永久链接 /run/<slug>/
distance: 10.02                     # km
duration: "58:20"                   # 分:秒 或 时:分:秒
avg_hr: 134
max_hr: 149
elevation: 30                       # m
cadence: 178                        # 步/分
rpe: 4                              # 主观强度 1–10
weather: 小雨 6℃
route: 小区外环
shoes: 飞马41
categories: [轻松跑]                 # 训练类型，可多项
tags: [有氧, 晨跑]
---
```

`distance` 和 `duration` 是数据卡和统计页的基础，缺了这两个字段就只按普通文章样式显示；
其它字段缺了对应格子会自动隐藏。

## 跑量统计页

`/stats/` 每次构建时按当前内容自动重算，不需要手动维护：

- 概览：累计里程、次数、平均配速（总时长 ÷ 总里程）、累计小时、累计爬升、加权平均心率
- 月度柱状图：从最早记录所在月排到本月（最多 12 个月，空月留 3% 高的桩）
- 按月明细表：次数 / 里程 / 时长 / 平均配速
- 训练类型分布：按分类颜色画进度条
- 单次之最：最长单次、5–15 km 区间内最快平均配速、单次最大爬升

## 轨迹地图（可选）

佳明的 MCP 接口只给距离、分段、心率这些汇总，**没有坐标**，轨迹得自己从佳明 Connect 导出：

1. 网页版佳明 Connect 打开这次活动 → 右上角 `…` → 导出 GPX
2. 在仓库里跑（第二个参数是 `content/running/` 下的目录名，也就是 slug）：

```bash
python scripts/import_gpx.py ~/Downloads/活动.gpx 2026-12-15-easy-12k
```

脚本会生成两个文件，记录页的数据卡下方叠成一张地图卡片：

- `track.jpg`：高德路网底图（1240×744），导入时抓瓦片拼好、烘焙成静态图，页面不产生任何底图外部请求。
  GPX 是 WGS84，会先纠偏成 GCJ02，否则轨迹和路网差几百米。
- `track.svg`：轨迹线、起终点、左下角比例尺和 `© 高德地图` 署名，内联进页面、颜色跟随主题；
  暗色主题下底图整张反相压暗，轨迹层不受影响。

```bash
python scripts/import_gpx.py 下载目录/              # 批量：按 GPX 时间戳对上 content/running/<日期>-* 目录
python scripts/import_gpx.py 活动.gpx <slug> --svg  # 没网/不想抓底图：只出纯形状
```

- 只提交 `track.jpg` + `track.svg`，**不要提交 GPX 原始文件**——里面是精确到米的坐标，等于公开住址和常跑路线。
- 底图瓦片缓存在 `%TEMP%/runlog-tiles`，重跑同一条不会重复下载；抓不到一半瓦片会自动退回纯形状版。
- 没有这两个文件的记录和以前完全一样，不会出现空卡片。
- 底图来自高德，个人非商用的博客用它一般没问题；介意就去掉 `track.jpg`，只留 `track.svg`。

## 本地预览

```bash
hugo server            # 打开 http://127.0.0.1:1313/Runlog.github.io/
```

因为线上是 `https://blogforlife.github.io/Runlog.github.io/` 这种**子路径**站点，
本地预览也带同样的前缀，根路径 `/` 会 404，这是正常的。
只想看内容可加 `--baseURL http://127.0.0.1:1313/`。

构建产物检查：

```bash
hugo --gc --minify
```

## 发布

```bash
git add -A
git commit -m "新增一条记录：..."
git push
```

推到 `main` 后 `.github/workflows/hugo.yaml` 会自动：装 Hugo extended + Dart Sass →
`hugo --gc --minify --baseURL <Pages 地址>/` → 上传 artifact → 部署到 GitHub Pages。
构建历史看仓库的 Actions 页签（Pages 用 `build_type=workflow`，所以 Settings → Pages 的
Build and deployment 显示为 GitHub Actions，没有单独的 Pages 构建日志）。

## 每日自动同步（佳明 → 博客）

每天早上 10:00 由 DSH 的定时任务跑 `scripts\daily-sync.ps1`，链路是：

```
佳明活动 → scripts\sync_garmin.py 生成 content\running\<日期>-<类型>-<公里>k\index.md
        → hugo --gc --minify
        → git commit + push
        → 轮询线上 URL，等 GitHub Pages 部署完
```

手动跑一次（推荐任何时候生成/补发记录都用它）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\daily-sync.ps1
```

退出码：`0` 正常（有新记录并已上线，或本来就没有新记录）、`2` 佳明 token 失效、
`3` 构建失败、`4` 提交/推送失败、`5` 推送后线上验证超时。输出结尾的 `RESULT:` 行是结论：
`PUBLISHED` / `NO_NEW` / `AUTH_FAILED` / `BUILD_FAILED` / `PUSH_FAILED` / `VERIFY_TIMEOUT`。

只拉数据不发布：

```powershell
python scripts\sync_garmin.py            # 写文件
python scripts\sync_garmin.py --dry-run  # 只打印将要写什么
python scripts\sync_garmin.py --since 2026-12-01 --limit 30
```

- 默认只同步「已有记录最早月份的第一天」之后的训练，所以不会把博客之前的历史跑量也灌进来。
- 分类按佳明活动名（含“阈值/节奏”算节奏跑、“长距离”算长距离、“恢复”算恢复跑，其余按有氧）、
  距离和配速判断；自动生成的记录统一带 `自动同步` 标签，方便以后筛选重写。
- 佳明登录复用 MCP 的 token 目录 `D:\DSH-work\.garmin-tokens-cn`（环境变量 `GARMIN_TOKEN_DIR`
  可覆盖）。token 过期时会输出 `AUTH_FAILED`，此时在佳明 MCP 客户端里重新登录一次即可，脚本不用改。
- 轨迹图不会自动生成（佳明接口没有坐标），需要的话按上面「轨迹地图」手动导入 GPX。

## 维护备注

- 主题是 git submodule。克隆时用 `git clone --recurse-submodules`，或事后 `git submodule update --init --recursive`。
- 主题升级：`git -C themes/hugo-theme-stack fetch --tags && git -C themes/hugo-theme-stack checkout <tag>`，再提交 submodule 指针。
- 站点覆盖了主题的 `article/components/details.html`、`article/components/content.html`
  （内含 `run/card`、`run/map` 两个 partial）、`article-list/compact.html`、`footer/footer.html`、
  `head/custom-font.html`。以后升级主题若这几个文件结构变了，需要把新逻辑同步进站点版本，
  否则列表数据行、记录页数据卡或字体钩子可能对不上。
- 轨迹来自 `scripts/import_gpx.py`：GPX 抽稀（4 m 间距 + 道格拉斯-普克 1.2 m）→ 高德底图 `track.jpg` +
  叠加层 `track.svg`；GPX 本身不进仓库。
- 暗色模式：`assets/css/run.css` 里用 `--run-accent`（亮色 `#0e7490` / 暗色 `#67e8f9`）单独配色，
  因为主题的 `--accent-color` 在暗色下是近白色，数字会糊。
