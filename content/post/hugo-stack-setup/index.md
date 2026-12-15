---
title: 用 Hugo + Stack 搭建这个博客
description: 从零开始：装 Hugo、装主题、写第一篇文章、本地预览，再到发布上线的完整流程。
date: 2026-12-15
slug: hugo-stack-setup
image: cover.jpg
categories:
    - 技术
tags:
    - Hugo
    - Stack
    - 教程
---

这个博客是用 Hugo + [hugo-theme-stack](https://github.com/CaiJimmy/hugo-theme-stack) 搭的。整个过程不复杂，这里留下一份可复现的记录。

## 一、安装 Hugo（Windows）

最省事的方式是用 winget 装扩展版（Stack 主题需要 **extended** 版本来编译 SCSS）：

```powershell
winget install --id Hugo.Hugo.Extended -e
```

装完**重新打开一个终端**，确认版本：

```bash
hugo version
```

建议 Hugo ≥ 0.157.0（Stack v4 的最低要求）。

## 二、创建站点并安装主题

```bash
# 在空目录里初始化
git init

# 以 git 子模块方式添加主题，顺便锁定版本
git submodule add https://github.com/CaiJimmy/hugo-theme-stack themes/hugo-theme-stack
cd themes/hugo-theme-stack && git checkout v4.0.4 && cd ../..
```

然后新建 `hugo.toml`，至少要有这几行：

```toml
baseURL = "http://localhost:1313/"
title = "我的博客"
theme = "hugo-theme-stack"
languageCode = "zh-cn"
defaultContentLanguage = "zh-cn"
hasCJKLanguage = true
```

## 三、目录结构长什么样

```
我的博客/
├── hugo.toml              # 全部站点配置都在这里
├── content/
│   ├── post/              # 文章，每篇一个文件夹
│   │   └── hello-world/
│   │       ├── index.md   # 正文 + front matter
│   │       └── cover.jpg   # 封面图（同名写在 front matter 里）
│   └── page/              # 关于、归档、搜索这些独立页面
├── assets/img/avatar.png  # 头像、favicon
└── themes/hugo-theme-stack
```

## 四、写一篇文章

```bash
hugo new content post/my-first-note/index.md
```

front matter 里常用的字段：

```yaml
title: 文章标题
description: 摘要，会显示在列表和搜索结果里
date: 2026-12-15
slug: my-first-note      # 决定链接：/p/my-first-note/
image: cover.jpg         # 封面图，相对本文件夹
categories: [技术]
tags: [Hugo, 笔记]
toc: true                # 是否显示目录
```

写完把 `draft: true` 去掉（或者预览时加 `-D`）。

## 五、本地预览

```bash
hugo server -D
```

打开 <http://localhost:1313> 就能看到效果，改文件会自动刷新。

## 六、生成静态文件

```bash
hugo --gc --minify
```

产物在 `public/` 目录，扔到任何静态托管上就行 —— GitHub Pages、Cloudflare Pages、Netlify、Vercel 都可以。

> 上线前记得把 `hugo.toml` 里的 `baseURL` 改成真实域名，否则 RSS 和分享链接会指向 localhost。

## 七、下一步可以折腾的

| 想做的事 | 改哪里 |
| --- | --- |
| 换头像、改副标题 | `hugo.toml` 的 `[params.sidebar]` |
| 加评论 | `[params.comments]`，`enabled = true` |
| 加统计 | 主题的 `layouts/partials/head` 里插脚本 |
| 换配色 | 主题 `assets/scss` 下的变量 |
