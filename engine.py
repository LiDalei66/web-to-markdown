"""
Crawler engine: orchestration, crawl modes, retry/save plumbing.
"""

import fnmatch
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md

from detectors import detect_content_area, detect_nav_links, extract_links_from_page, remove_noise
from processors import default_pipeline, load_processor, Pipeline

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

SITEMAP_PATHS = [
    "sitemap.xml",
    "sitemap_index.xml",
    "wp-sitemap.xml",
    "sitemap-index.xml",
    "post-sitemap.xml",
    "page-sitemap.xml",
]


@dataclass
class CrawlerConfig:
    base_url: str
    output_dir: Path = Path("output")
    mode: str = "single"          # single | recursive | sitemap | nav
    content_selector: str | None = None
    nav_selector: str | None = None
    max_depth: int = 3
    delay: float = 0.5
    auto_clean: bool = True
    include_patterns: list[str] = field(default_factory=list)
    exclude_patterns: list[str] = field(default_factory=list)
    extra_processors: list[str] = field(default_factory=list)
    user_agent: str = DEFAULT_UA
    verbose: bool = False
    dry_run: bool = False
    no_frontmatter: bool = False


class CrawlerEngine:
    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.user_agent
        self.visited: set[str] = set()
        self.stats = {"processed": 0, "succeeded": 0, "skipped": 0, "errors": 0}

    def run(self) -> dict:
        config = self.config
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        if config.mode == "single":
            urls = [config.base_url.rstrip("/")]
        elif config.mode == "nav":
            urls = self._discover_nav()
        elif config.mode == "recursive":
            urls = self._discover_recursive()
        elif config.mode == "sitemap":
            urls = self._discover_sitemap()
        else:
            raise ValueError(f"Unknown mode: {config.mode}")

        if not urls:
            print("No URLs discovered.")
            return self.stats

        if config.dry_run:
            print(f"Dry run: {len(urls)} URLs would be processed:")
            for u in urls:
                print(f"  {u}")
            return self.stats

        for i, url in enumerate(urls, 1):
            self._log(f"[{i}/{len(urls)}] {url}")
            result = self._process_page(url)
            if result:
                md_content, meta = result
                try:
                    self._save(url, md_content, meta)
                    self.stats["succeeded"] += 1
                    self._log(f"  -> saved")
                except OSError as e:
                    self._log(f"  ERROR writing file: {e}")
                    self.stats["errors"] += 1
            self.stats["processed"] += 1

            if i < len(urls):
                time.sleep(config.delay)

        print(f"\nCrawl complete!")
        print(f"  Pages processed: {self.stats['processed']}")
        print(f"  Pages succeeded:  {self.stats['succeeded']}")
        print(f"  Pages skipped:     {self.stats['skipped']}")
        print(f"  Errors:            {self.stats['errors']}")
        print(f"  Output: {config.output_dir.resolve()}")
        return self.stats

    # --- URL discovery ---

    def _discover_nav(self) -> list[str]:
        config = self.config
        html = self._fetch(config.base_url)
        if not html:
            return []

        soup = BeautifulSoup(html, "lxml")
        if config.nav_selector:
            links = []
            seen = set()
            base_domain = urlparse(config.base_url).netloc
            for a in soup.select(config.nav_selector):
                href = a.get("href", "").strip()
                if not href or href.startswith("#"):
                    continue
                abs_url = urljoin(config.base_url, href.rstrip("/"))
                if urlparse(abs_url).netloc != base_domain:
                    continue
                abs_url = abs_url.split("#")[0]
                if abs_url not in seen:
                    seen.add(abs_url)
                    links.append(abs_url)
            return links
        else:
            return detect_nav_links(soup, config.base_url)

    def _discover_recursive(self) -> list[str]:
        config = self.config
        start_url = config.base_url.rstrip("/")
        queue: list[tuple[str, int]] = [(start_url, 0)]
        base_domain = urlparse(start_url).netloc
        base_path = urlparse(start_url).path.rstrip("/") or "/"
        discovered: list[str] = []
        seen: set[str] = set()

        while queue:
            url, depth = queue.pop(0)
            if url in seen:
                continue
            if depth > config.max_depth:
                continue
            if not self._matches_filter(url):
                continue

            seen.add(url)
            discovered.append(url)

            if depth >= config.max_depth:
                continue

            html = self._fetch(url)
            if not html:
                continue

            soup = BeautifulSoup(html, "lxml")
            for link in extract_links_from_page(soup, url):
                if link not in seen:
                    # Only follow links that share the base path prefix
                    link_path = urlparse(link).path.rstrip("/") or "/"
                    if link_path.startswith(base_path):
                        queue.append((link, depth + 1))

            if config.delay:
                time.sleep(config.delay)

        return discovered

    def _discover_sitemap(self) -> list[str]:
        config = self.config
        base = config.base_url.rstrip("/")
        base_domain = urlparse(base).netloc
        all_urls: list[str] = []
        seen: set[str] = set()

        for sp in SITEMAP_PATHS:
            sitemap_url = f"{base}/{sp}"
            urls = self._fetch_sitemap(sitemap_url, base_domain, seen)
            if urls:
                all_urls.extend(urls)

        return all_urls

    def _fetch_sitemap(self, url: str, base_domain: str, seen: set[str]) -> list[str]:
        """Recursively fetch sitemap XML, handling nested sitemap indexes."""
        html = self._fetch(url)
        if not html:
            return []

        soup = BeautifulSoup(html, "xml")
        if not soup.find():
            soup = BeautifulSoup(html, "lxml")

        urls = []

        # Check if this is a sitemap index (pointing to other sitemaps)
        sitemap_tags = soup.find_all("sitemap")
        if sitemap_tags:
            for st in sitemap_tags:
                loc = st.find("loc")
                if loc and loc.get_text(strip=True):
                    child_url = loc.get_text(strip=True)
                    if child_url not in seen:
                        seen.add(child_url)
                        urls.extend(self._fetch_sitemap(child_url, base_domain, seen))
            return urls

        # Regular sitemap: extract <loc> from <url> elements
        for url_tag in soup.find_all("url"):
            loc = url_tag.find("loc")
            if not loc:
                continue
            loc_text = loc.get_text(strip=True)
            if not loc_text:
                continue
            if urlparse(loc_text).netloc != base_domain:
                continue
            clean = loc_text.split("#")[0].rstrip("/")
            if clean not in seen and self._matches_filter(clean):
                seen.add(clean)
                urls.append(clean)

        return urls

    # --- Page processing ---

    def _fetch(self, url: str) -> str | None:
        """Fetch a URL with one retry on failure."""
        for attempt in range(2):
            try:
                resp = self.session.get(url, timeout=30)
                resp.raise_for_status()
                return resp.text
            except requests.RequestException as e:
                if attempt == 0:
                    self._log(f"  RETRY after: {e}")
                    time.sleep(2)
                else:
                    self._log(f"  ERROR: {e}")
                    self.stats["skipped"] += 1
                    return None

    def _process_page(self, url: str) -> tuple[str, dict] | None:
        """Full pipeline for a single URL. Returns (markdown, metadata) or None."""
        html = self._fetch(url)
        if not html:
            return None

        soup = BeautifulSoup(html, "lxml")

        # Extract content
        if self.config.content_selector:
            matches = soup.select(self.config.content_selector)
            if not matches:
                self._log("  WARNING: selector matched nothing, using auto-detect")
                content_el = detect_content_area(soup)
            elif len(matches) == 1:
                content_el = matches[0]
            else:
                # Multiple matches: pick the one with the most text
                content_el = max(matches, key=lambda e: len(e.get_text(strip=True)))
        else:
            content_el = detect_content_area(soup)

        if not content_el:
            self._log("  WARNING: no content area found")
            self.stats["skipped"] += 1
            return None

        # Remove noise
        if self.config.auto_clean:
            remove_noise(content_el)

        # Build pipeline
        pipeline = default_pipeline()
        for pspec in self.config.extra_processors:
            try:
                pipeline.add(load_processor(pspec))
            except Exception as e:
                self._log(f"  ERROR loading processor '{pspec}': {e}")
                self.stats["errors"] += 1
                return None

        # Run processors
        context = {"url": url, "base_url": self.config.base_url}
        cleaned_html = pipeline.run(str(content_el), context)

        # Convert to markdown
        markdown_text = md(
            cleaned_html,
            heading_style="atx",
            bullets="-",
            strip=["script", "style", "meta", "link"],
        ).strip()

        if not markdown_text or len(markdown_text) < 20:
            self._log("  WARNING: empty or very short markdown output")
            self.stats["skipped"] += 1
            return None

        # Extract title
        title = ""
        h1 = content_el.find("h1")
        if h1:
            title = h1.get_text(strip=True)
        if not title:
            title_tag = soup.find("title")
            if title_tag:
                title = title_tag.get_text(strip=True)

        meta = {
            "title": title,
            "source": url,
        }
        return markdown_text, meta

    def _save(self, url: str, markdown_text: str, meta: dict) -> None:
        """Save markdown to output directory, mirroring URL path structure."""
        parsed = urlparse(url)
        path = parsed.path.strip("/")
        if not path:
            path_parts = []
        else:
            path_parts = path.split("/")
        # Remove index.html/html suffix from last part
        if path_parts:
            last = path_parts[-1]
            if last in ("index.html", "index.htm"):
                path_parts.pop()
            elif last.endswith((".html", ".htm")):
                path_parts[-1] = last.rsplit(".", 1)[0]

        # Truncate long path segments for Windows MAX_PATH
        path_parts = [p[:50] for p in path_parts]

        dir_path = self.config.output_dir.joinpath(*path_parts)
        dir_path.mkdir(parents=True, exist_ok=True)
        filepath = dir_path / "index.md"

        with open(filepath, "w", encoding="utf-8") as f:
            if not self.config.no_frontmatter:
                f.write("---\n")
                for k, v in meta.items():
                    f.write(f'{k}: "{v}"\n')
                f.write("---\n\n")
            f.write(markdown_text)

    def _matches_filter(self, url: str) -> bool:
        """Check if URL matches include/exclude patterns."""
        path = urlparse(url).path
        for pat in self.config.exclude_patterns:
            if fnmatch.fnmatch(path, pat):
                return False
        if self.config.include_patterns:
            for pat in self.config.include_patterns:
                if fnmatch.fnmatch(path, pat):
                    return True
            return False
        return True

    def _log(self, msg: str) -> None:
        if self.config.verbose:
            print(msg)
