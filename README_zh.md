# Web to Markdown

[English](README.md)

通用网站内容抓取工具，自动将网页转换为本地 Markdown 文件。支持自动检测内容区域、多种爬取模式、可插拔内容处理器。

## 安装

```bash
pip install -r requirements.txt
```

## 快速开始

```bash
# 抓取单个页面（自动检测内容区域）
python crawler.py https://example.com/doc.html

# 交互模式（运行后粘贴网址）
python crawler.py
```

## 四种爬取模式

| 模式 | 说明 | 示例 |
|------|------|------|
| `single` | 只抓取给定 URL | `python crawler.py URL` |
| `nav` | 从导航/侧边栏发现所有页面 | `python crawler.py URL -m nav` |
| `recursive` | BFS 递归爬取，按深度限制 | `python crawler.py URL -m recursive -d 2` |
| `sitemap` | 通过 sitemap.xml 发现页面 | `python crawler.py URL -m sitemap` |

## 常用选项

```bash
# 指定内容选择器
python crawler.py URL -s ".article-content"

# 过滤 URL
python crawler.py URL -m recursive -i "*/docs/*" -e "*/draft/*"

# 预览模式（不下载）
python crawler.py URL -m recursive --dry-run

# 不生成 YAML 头
python crawler.py URL --no-frontmatter

# 自定义处理器插件
python crawler.py URL -p my_module:MyProcessor
```

生成的文件保存在 `output/` 目录下，按 URL 路径镜像组织。

## 依赖

- Python 3.9+
- requests
- beautifulsoup4
- markdownify
- lxml
