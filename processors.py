"""Pluggable HTML content processors for the crawl pipeline."""

import importlib
from abc import ABC, abstractmethod
from urllib.parse import urljoin, unquote

from bs4 import BeautifulSoup


class ContentProcessor(ABC):
    """Base class for content processors that transform HTML soup in-place."""

    name: str = "unnamed"

    @abstractmethod
    def process(self, soup: BeautifulSoup, context: dict) -> None:
        """
        Transform soup in-place.
        context keys: 'url', 'base_url', 'config' (CrawlerConfig)
        """
        ...


class ImageUrlFixer(ContentProcessor):
    """Convert relative image URLs to absolute, handle lazy loading."""

    name = "image-url-fixer"

    def process(self, soup: BeautifulSoup, context: dict) -> None:
        base_url = context.get("base_url", "")

        for img in soup.find_all("img"):
            src = img.get("data-src") or img.get("data-lazy-src") or img.get("src") or ""
            if src and not src.startswith(("http://", "https://", "data:")):
                img["src"] = urljoin(base_url, src)

            # Remove lazy-load attributes
            for attr in ("data-src", "data-lazy-src", "data-fancybox", "data-sizes", "loading"):
                if img.get(attr):
                    del img[attr]

            # Remove lazyload class
            classes = img.get("class", [])
            if "lazyload" in classes:
                img["class"] = [c for c in classes if c != "lazyload"]
                if not img["class"]:
                    del img["class"]

        # Handle srcset: pick the first (largest) candidate
        for source in soup.find_all("source"):
            srcset = source.get("srcset") or source.get("data-srcset") or ""
            if srcset:
                first = srcset.split(",")[0].strip().split(" ")[0]
                if first and not first.startswith(("http://", "https://")):
                    source["srcset"] = urljoin(base_url, first)


class CodeBlockCleaner(ContentProcessor):
    """Normalize code blocks from various highlight libraries."""

    name = "code-block-cleaner"

    def process(self, soup: BeautifulSoup, context: dict) -> None:
        # Bilibili format: <pre lang="language-xxx" codecontent="URL-encoded-code">
        for pre in soup.find_all("pre", attrs={"codecontent": True}):
            raw = pre.get("codecontent", "")
            if raw:
                code_text = unquote(raw)
                lang = ""
                lang_attr = pre.get("lang", "")
                if lang_attr.startswith("language-"):
                    lang = lang_attr.replace("language-", "")
            else:
                code_text = pre.get_text()
                lang = ""

            new_pre = soup.new_tag("pre")
            if lang:
                new_pre["class"] = f"language-{lang}"
            new_code = soup.new_tag("code")
            new_code.string = code_text
            new_pre.append(new_code)
            pre.replace_with(new_pre)

        # highlight.js table format: figure.highlight > table > td.code
        for figure in soup.find_all("figure", class_="highlight"):
            code_td = figure.select_one("td.code")
            if not code_td:
                figure.decompose()
                continue

            lang = ""
            for cls in figure.get("class", []):
                if cls != "highlight":
                    lang = cls
                    break

            for br in code_td.find_all("br"):
                br.replace_with("\n")

            code_text = code_td.get_text()

            pre_tag = soup.new_tag("pre")
            if lang:
                pre_tag["class"] = f"language-{lang}"
            code_tag = soup.new_tag("code")
            code_tag.string = code_text
            pre_tag.append(code_tag)
            figure.replace_with(pre_tag)

        # Generic pre > code blocks: ensure <br> becomes newline
        for pre in soup.find_all("pre"):
            code = pre.find("code")
            target = code if code else pre
            for br in target.find_all("br"):
                br.replace_with("\n")


class SanitizeProcessor(ContentProcessor):
    """Final cleanup: remove empty tags, event handlers, residual junk."""

    name = "sanitize"

    # Tags that carry no meaning in markdown output
    STRIP_TAGS = {"script", "style", "meta", "link", "noscript", "iframe", "object", "embed"}
    # Attributes to strip
    STRIP_ATTRS = {
        "onclick", "onload", "onerror", "onmouseover", "onmouseout",
        "onchange", "onsubmit", "onfocus", "onblur", "onkeydown",
        "onkeyup", "onkeypress",
    }

    def process(self, soup: BeautifulSoup, context: dict) -> None:
        # Remove meaningless tags
        for tag_name in self.STRIP_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        # Strip event handler attributes
        for el in soup.find_all(True):
            for attr in self.STRIP_ATTRS:
                if el.get(attr):
                    del el[attr]

            # Remove empty style attributes
            if not el.get("style", "").strip():
                del el["style"]


class Pipeline:
    """Runs a sequence of ContentProcessors on HTML content.

    HTML is parsed once, all processors mutate the same soup in-place,
    then serialized once at the end."""

    def __init__(self, processors: list[ContentProcessor] | None = None):
        self.processors: list[ContentProcessor] = processors or []

    def add(self, processor: ContentProcessor) -> None:
        self.processors.append(processor)

    def run(self, html: str, context: dict) -> str:
        soup = BeautifulSoup(html, "lxml")
        for proc in self.processors:
            proc.process(soup, context)
        return str(soup)


def default_pipeline() -> Pipeline:
    return Pipeline([
        ImageUrlFixer(),
        CodeBlockCleaner(),
        SanitizeProcessor(),
    ])


def load_processor(spec: str) -> ContentProcessor:
    """Load a processor from 'module.path:ClassName' spec via importlib."""
    if ":" not in spec:
        raise ValueError(f"Processor spec must be 'module:ClassName', got: {spec}")
    module_path, class_name = spec.split(":", 1)
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)
    if not issubclass(cls, ContentProcessor):
        raise TypeError(f"{class_name} is not a ContentProcessor subclass")
    return cls()
