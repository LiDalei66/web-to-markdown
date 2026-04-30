# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

通用网站 → Markdown 爬虫工具。支持自动检测内容区域、多种爬取模式、可插拔的内容处理器。

## 运行方式

```bash
pip install -r requirements.txt

# 单页模式 - 自动检测内容区域
python crawler.py https://example.com/docs/page.html

# 导航模式 - 从侧边栏/导航树发现页面
python crawler.py https://example.com/docs/ -m nav

# 递归模式 - BFS 爬取，深度限制
python crawler.py https://example.com/docs/ -m recursive -d 2

# Sitemap 模式 - 解析 sitemap.xml
python crawler.py https://example.com/ -m sitemap

# 指定 CSS 选择器（跳过自动检测）
python crawler.py https://example.com/ -s ".article-content"

# 预览模式下不下载
python crawler.py https://example.com/ -m recursive --dry-run
```

输出保存在 `output/` 目录下，按 URL 路径镜像组织为 `path/to/page/index.md`。

## 文件架构 (4个模块)

| 文件 | 职责 |
|------|------|
| `crawler.py` | CLI 入口，argparse，构建 `CrawlerConfig`，调度 `CrawlerEngine` |
| `engine.py` | `CrawlerConfig` dataclass + `CrawlerEngine` 编排引擎（4种模式、HTTP重试、流水线、保存） |
| `detectors.py` | 自动检测：内容区域（多层优先选择器）、噪音移除、导航链接提取 |
| `processors.py` | `ContentProcessor` ABC + `Pipeline` + 3个内置处理器 |

## 处理流水线

```
URL → fetch(重试1次, 2s退避) → parse HTML → extract_content(selector或自动检测)
→ remove_noise(可选) → Pipeline(ImageUrlFixer → CodeBlockCleaner → SanitizeProcessor → 用户处理器)
→ markdownify → save(index.md + YAML front matter)
```

HTML 只解析一次，所有处理器在同一 soup 对象上原地操作，只序列化一次。

## 爬取模式

| 模式 | URL 发现 | 适用场景 |
|------|----------|---------|
| `single` | 仅给定URL | 单个页面 |
| `recursive` | BFS, 从每页提取同域同路径前缀链接，受 depth 和 include/exclude 控制 | 文档站点 |
| `sitemap` | 解析 sitemap.xml (支持嵌套 sitemap index) | 任何有 sitemap 的站点 |
| `nav` | 解析导航结构 (selector 或 auto-detect) | 有侧边栏/导航的站点 |

## 自定义处理器

创建 Python 文件，继承 `ContentProcessor`：

```python
from processors import ContentProcessor

class HexoInnerBody(ContentProcessor):
    name = "hexo-inner-body"
    def process(self, soup, context):
        article = soup.select_one("article")
        if article:
            inner_body = article.find("body")
            if inner_body:
                article.clear()
                for child in list(inner_body.children):
                    article.append(child.extract() if hasattr(child, 'extract') else child)
```

使用: `python crawler.py URL -p my_module:HexoInnerBody`

## 已知限制

- 仅处理静态 HTML 页面（不支持 JavaScript 渲染的 SPA）
- 自动检测的导航容器选择器（`.sidebar`, `.nav`, `.menu` 等）不匹配所有站点，需手动 `--nav-selector`
- Windows MAX_PATH (260字符) — 路径段截断为 50 字符规避

## Python 环境

此机器上需使用 `python` 而非 `python3`。Python 位于 `F:/python/python3.13.3/python.exe`。
