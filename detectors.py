"""Auto-detection heuristics for content area, nav links, and noise elements."""

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

# Priority-ordered selectors for content detection
CONTENT_SELECTORS = [
    # Tier 1 — Semantic
    "article",
    "main",
    '[role="main"]',
    # Tier 2 — Common CMS/SSG class patterns
    ".post-content",
    ".article-content",
    ".entry-content",
    ".markdown-body",
    ".content-body",
    ".page-content",
    ".post-body",
    ".article-body",
    ".post",
    ".article",
    ".document-content",
    ".doc-content",
    # Tier 3 — Common IDs
    "#content",
    "#main-content",
    "#article",
    "#post",
    "#main",
    "#page-content",
    "#doc-content",
    # Tier 4 — Broader patterns
    ".content",
    ".main",
    ".document",
    ".page",
    # Tier 5 — Fallback
    "body",
]

NOISE_SELECTORS = [
    "nav",
    "header",
    "footer",
    ".sidebar",
    ".nav",
    ".navigation",
    ".menu",
    ".advertisement",
    ".ads",
    ".ad",
    ".social-share",
    ".comments",
    "#comments",
    ".share-buttons",
    ".related-posts",
    "script",
    "style",
    "noscript",
    "iframe",
    ".toc",
    ".table-of-contents",
    '[role="navigation"]',
    '[role="banner"]',
    '[role="contentinfo"]',
    '[role="complementary"]',
    ".pagination",
    ".breadcrumbs",
    ".breadcrumb",
    # Bilibili ToC / author info
    ".opus-toc",
    ".opus-toc__panel",
    ".opus-toc__entry",
    ".opus-module-author",
    ".dyn-original-info",
    ".bili-dyn-header",
    # Generic: any element whose class contains 'toc' or 'ToC'
    '[class*="-toc"]',
    '[class*="_toc"]',
]

NAV_CONTAINERS = [
    "nav a[href]",
    ".sidebar a[href]",
    ".nav a[href]",
    ".menu a[href]",
    ".toc a[href]",
    '[role="navigation"] a[href]',
    ".docs-nav a[href]",
    ".table-of-contents a[href]",
]

MIN_CONTENT_LENGTH = 100


def detect_content_area(soup: BeautifulSoup) -> Tag | None:
    """Find the main content element using priority-ordered selectors.

    Returns the first matching element with >= MIN_CONTENT_LENGTH chars
    of visible text, or <body> as last resort.
    """
    for selector in CONTENT_SELECTORS:
        matches = soup.select(selector)
        for el in matches:
            text = el.get_text(strip=True)
            if len(text) >= MIN_CONTENT_LENGTH:
                # Prefer the innermost match with enough text
                return el

    # Ultimate fallback
    body = soup.find("body")
    if body:
        return body
    return soup


def remove_noise(soup: Tag) -> None:
    """Remove navigation, ads, scripts, and other non-content elements.

    Operates in-place on the given Tag (should be the content sub-tree).
    """
    seen_targets = set()
    for selector in NOISE_SELECTORS:
        for el in soup.select(selector):
            # Skip if this element is the root being cleaned
            if el is soup:
                continue
            # Skip if a parent was already removed
            parent = el
            skip = False
            while parent and parent is not soup:
                if hash(parent) in seen_targets:
                    skip = True
                    break
                parent = parent.parent
            if skip:
                continue
            seen_targets.add(hash(el))
            el.decompose()


def detect_nav_links(soup: BeautifulSoup, base_url: str) -> list[str]:
    """Find navigation links by trying common nav container selectors.

    Returns deduplicated, normalized absolute URLs from the best-matching container.
    """
    base_domain = urlparse(base_url).netloc
    best_links: list[str] = []
    best_count = 0

    for selector in NAV_CONTAINERS:
        links = []
        seen = set()
        for a in soup.select(selector):
            href = a.get("href", "").strip()
            if not href or href.startswith("#") or href.startswith("javascript:"):
                continue
            abs_url = urljoin(base_url, href)
            # Only same-domain links
            if urlparse(abs_url).netloc != base_domain:
                continue
            # Strip fragment and trailing index.html
            abs_url = abs_url.split("#")[0].rstrip("/")
            if abs_url not in seen:
                seen.add(abs_url)
                links.append(abs_url)

        if len(links) > best_count:
            best_count = len(links)
            best_links = links

    return best_links


def extract_links_from_page(soup: BeautifulSoup, base_url: str) -> list[str]:
    """Extract all same-domain <a href> links from a page (for recursive crawling)."""
    # Ensure base URL has trailing slash so urljoin treats it as a directory,
    # but only if the last path segment doesn't look like a file
    parsed = urlparse(base_url)
    if not base_url.endswith("/") and not parsed.path.endswith((".html", ".htm", ".php", ".asp", ".aspx")):
        base_url = base_url.rstrip("/") + "/"
    base_domain = urlparse(base_url).netloc
    links = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        if href.startswith("mailto:") or href.startswith("tel:"):
            continue
        abs_url = urljoin(base_url, href)
        parsed = urlparse(abs_url)
        if parsed.netloc != base_domain:
            continue
        # Strip fragment
        abs_url = abs_url.split("#")[0].rstrip("/")
        if abs_url not in seen:
            seen.add(abs_url)
            links.append(abs_url)

    return links
