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

## 上线

1. 把 `hugo.toml` 里的 `baseURL` 改成真实地址（例如 `https://example.com/`）
2. `hugo --gc --minify` 生成 `public/`
3. 把 `public/` 传到任意静态托管：GitHub Pages、Cloudflare Pages、Netlify、Vercel、对象存储都行

用 GitHub Pages 的话，直接把仓库推到 GitHub，在仓库设置里选 GitHub Actions → Hugo 模板即可自动构建。

## 主题维护

主题是 git 子模块，不在本仓库里重复存储：

```bash
# 新机器上拉代码时带上主题
git clone --recursive <仓库地址>

# 升级主题
cd themes/hugo-theme-stack && git fetch --tags && git checkout v4.x.x && cd ../..
```

改完 `hugo.toml` 或主题后记得 `hugo --gc --minify` 重新生成。
