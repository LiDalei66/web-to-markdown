#!/usr/bin/env python3
"""
General-purpose website-to-markdown crawler.

Usage:
    python crawler.py URL                          # single page, auto-detect
    python crawler.py URL -m nav                   # discover pages from navigation
    python crawler.py URL -m recursive -d 2        # BFS crawl with depth limit
    python crawler.py URL -m sitemap               # discover via sitemap.xml
    python crawler.py URL -s ".article" --dry-run  # preview discovered URLs
"""

import argparse
from pathlib import Path

from engine import CrawlerConfig, CrawlerEngine

MODES = ("single", "recursive", "sitemap", "nav")


def parse_args():
    p = argparse.ArgumentParser(
        description="Crawl a website and convert pages to markdown files.",
    )
    p.add_argument(
        "url", metavar="URL", nargs="?", default=None,
        help="Target website URL (if omitted, prompted interactively)",
    )
    p.add_argument(
        "-o", "--output", default="output", type=Path,
        help="Output directory (default: ./output)",
    )
    p.add_argument(
        "-m", "--mode", default="single", choices=MODES,
        help="Crawl mode (default: single)",
    )
    p.add_argument(
        "-d", "--depth", type=int, default=3,
        help="Max depth for recursive mode (default: 3)",
    )
    p.add_argument(
        "-s", "--selector",
        help="CSS selector for content area (default: auto-detect)",
    )
    p.add_argument(
        "--nav-selector",
        help="CSS selector for navigation links (default: auto-detect)",
    )
    p.add_argument(
        "--delay", type=float, default=0.5,
        help="Delay between requests in seconds (default: 0.5)",
    )
    p.add_argument(
        "--no-clean", action="store_true",
        help="Skip automatic nav/ad/script removal",
    )
    p.add_argument(
        "-i", "--include", dest="include_patterns", action="append", default=[],
        metavar="PATTERN",
        help="URL glob to include (repeatable)",
    )
    p.add_argument(
        "-e", "--exclude", dest="exclude_patterns", action="append", default=[],
        metavar="PATTERN",
        help="URL glob to exclude (repeatable)",
    )
    p.add_argument(
        "-p", "--processors", dest="extra_processors", action="append", default=[],
        metavar="SPEC",
        help="Extra processor as module:ClassName (repeatable)",
    )
    p.add_argument(
        "--user-agent",
        help="Custom User-Agent string",
    )
    p.add_argument(
        "--no-frontmatter", action="store_true",
        help="Omit YAML front matter in output files",
    )
    p.add_argument(
        "-v", "--verbose", action="store_true",
        help="Verbose logging",
    )
    p.add_argument(
        "--dry-run", action="store_true",
        help="List discovered URLs without downloading",
    )
    return p.parse_args()


def main():
    args = parse_args()

    url = args.url
    if not url:
        url = input("请输入网址: ").strip()
        if not url:
            print("未输入网址，退出。")
            return

    config = CrawlerConfig(
        base_url=url,
        output_dir=Path(args.output),
        mode=args.mode,
        max_depth=args.depth,
        content_selector=args.selector,
        nav_selector=args.nav_selector,
        delay=args.delay,
        auto_clean=not args.no_clean,
        include_patterns=args.include_patterns,
        exclude_patterns=args.exclude_patterns,
        extra_processors=args.extra_processors,
        user_agent=args.user_agent or CrawlerConfig.user_agent,
        verbose=args.verbose,
        dry_run=args.dry_run,
        no_frontmatter=args.no_frontmatter,
    )

    engine = CrawlerEngine(config)
    engine.run()


if __name__ == "__main__":
    main()
