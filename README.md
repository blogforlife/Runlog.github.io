# 我的博客

用 [Hugo](https://gohugo.io/) + [hugo-theme-stack](https://github.com/CaiJimmy/hugo-theme-stack) v4 搭的个人博客。

## 环境

| 依赖 | 版本 | 说明 |
| --- | --- | --- |
| Hugo extended | v0.172.3 | `winget install --id Hugo.Hugo.Extended -e`，主题要求 ≥ 0.157.0 |
| Dart Sass | 1.109.0 | 在 `C:\Users\moonl\tools\dart-sass`（已加入用户 PATH），编译主题的 SCSS |

> 打开新的终端后再执行下面的命令，新的 PATH 才会生效。验证：`hugo version` 和 `sass --version` 都有输出即可。

## 常用命令

```bash
# 本地预览（含草稿），改文件自动刷新 → http://localhost:1313
hugo server -D

# 生成静态文件到 public/
hugo --gc --minify

# 新建一篇文章：content/post/文章名/index.md
hugo new content post/文章名/index.md
```

## 目录结构

```
我的博客/
├── hugo.toml                  # 站点配置（标题、菜单、侧边栏、组件都在这里）
├── content/
│   ├── _index.md              # 首页（只用来挂"主页"菜单项）
│   ├── post/                  # 文章，每篇一个文件夹
│   │   ├── hello-world/
│   │   │   ├── index.md
│   │   │   └── cover.jpg      # 封面图
│   │   └── hugo-stack-setup/
│   ├── page/                  # 独立页面：关于 / 归档 / 搜索
│   │   ├── about/
│   │   ├── archives/
│   │   └── search/
│   └── categories/            # 分类卡片（颜色、描述）
├── assets/img/avatar.png      # 侧边栏头像 + favicon
├── themes/hugo-theme-stack/   # 主题（git 子模块，锁定 v4.0.4）
└── public/                    # 构建产物，已在 .gitignore 里
```

## 写一篇新文章

```bash
hugo new content post/我的第一篇笔记/index.md
```

front matter 常用字段：

```yaml
---
title: 文章标题
description: 摘要，显示在列表卡片和搜索结果里
date: 2026-12-15
slug: my-first-note        # 决定链接：/p/my-first-note/
image: cover.jpg           # 封面图，放在同目录，相对路径
categories: [技术]
tags: [Hugo, 笔记]
toc: true                  # 右侧目录，默认跟随 hugo.toml 的 params.article.toc
draft: true                # 草稿：hugo server -D 才显示，构建时跳过
---
```

## 想改哪里

| 想做的事情 | 位置 |
| --- | --- |
| 站点标题、副标题、头像 | `hugo.toml` → `title`、`[params.sidebar]` |
| 首页右侧组件（搜索/归档/分类/标签云） | `hugo.toml` → `[params.widgets].homepage` |
| 左侧菜单项 | 对应页面的 front matter 里 `menu.main`（权重越小越靠上） |
| 社交图标 | `hugo.toml` → `[[menu.social]]` |
| 深色模式默认值 | `hugo.toml` → `[params.colorScheme]`，`auto` / `light` / `dark` |
| 开评论 | `hugo.toml` → `[params.comments]`，`enabled = true` 并填 provider 参数 |
| 分类卡片的颜色 | `content/categories/<分类>/_index.md` → `style.background` |

## 上线（已接好 GitHub Pages 自动部署）

仓库：<https://github.com/blogforlife/Runlog.github.io>
站点：<https://blogforlife.github.io/Runlog.github.io/>

这个仓库名不是 `<用户名>.github.io`，属于「项目页」，地址带一层子路径，所以 `hugo.toml` 里的 `baseURL` 是本项目的完整地址。CI 里会用 `actions/configure-pages` 算出的实际地址覆盖它，所以以后**改仓库名只要改 `hugo.toml` 的 `baseURL`**，工作流不用动。

日常发布就一句话：

```bash
git add -A && git commit -m "更新文章" && git push
```

推送到 `main` 后 [.github/workflows/hugo.yaml](<.github/workflows/hugo.yaml>) 会自动：装 Hugo extended + Dart Sass → 构建 → 发布到 Pages，大约 1 分钟。也可以在仓库 Actions 页面手动 `Run workflow`。

要点：
- 仓库的 **Settings → Pages → Build and deployment → Source 必须选 GitHub Actions**（已开启）。`GITHUB_TOKEN` 无权创建 Pages 站点，所以工作流里不靠 `enablement` 自动开，缺这一步会在 `Setup Pages` 步骤报 `Resource not accessible by integration`
- 主题是子模块，工作流里 `submodules: recursive` 必选
- 想换自定义域名：在仓库 Settings → Pages 填域名，再改 `hugo.toml` 的 `baseURL`

## 主题维护

主题是 git 子模块，不在本仓库里重复存储：

```bash
# 新机器上拉代码时带上主题
git clone --recursive <仓库地址>

# 升级主题
cd themes/hugo-theme-stack && git fetch --tags && git checkout v4.x.x && cd ../..
```

改完 `hugo.toml` 或主题后记得 `hugo --gc --minify` 重新生成。
