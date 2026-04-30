# Web to Markdown

[中文](README_zh.md)

A general-purpose crawler that converts web pages to local Markdown files. Supports auto-detection of content areas, multiple crawl modes, and pluggable content processors.

## Installation

```bash
pip install -r requirements.txt
```

## Quick Start

```bash
# Single page (auto-detect content)
python crawler.py https://example.com/doc.html

# Interactive mode (paste URL after running)
python crawler.py
```

## Crawl Modes

| Mode | Description | Example |
|------|-------------|---------|
| `single` | One URL only | `python crawler.py URL` |
| `nav` | Discover pages from sidebar/navigation | `python crawler.py URL -m nav` |
| `recursive` | BFS crawl with depth limit | `python crawler.py URL -m recursive -d 2` |
| `sitemap` | Discover via sitemap.xml | `python crawler.py URL -m sitemap` |

## Common Options

```bash
# Specify content selector
python crawler.py URL -s ".article-content"

# Filter URLs
python crawler.py URL -m recursive -i "*/docs/*" -e "*/draft/*"

# Dry run (preview only)
python crawler.py URL -m recursive --dry-run

# Skip YAML front matter
python crawler.py URL --no-frontmatter

# Custom processor plugin
python crawler.py URL -p my_module:MyProcessor
```

Output is saved to `output/`, mirroring the URL path structure.

## Dependencies

- Python 3.9+
- requests
- beautifulsoup4
- markdownify
- lxml
