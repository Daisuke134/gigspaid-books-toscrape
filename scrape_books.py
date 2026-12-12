#!/usr/bin/env python3
"""Scrape every book on books.toscrape.com to CSV.

Output columns: title, price, rating, availability, category, url

The catalogue lists 1,000 books over 50 pages (20 per page). Title, price,
rating and availability come from the catalogue card. The category is only on
the book detail page (breadcrumb), so each detail page is fetched once, with a
polite delay between requests.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser

BASE = "https://books.toscrape.com/"
CATALOGUE = BASE + "catalogue/"
USER_AGENT = "gigspaid-books-scraper/1.0 (+https://github.com/Daisuke134/gigspaid-books-toscrape)"
RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def fetch(url: str, retries: int = 3, delay: float = 0.05) -> str:
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                body = resp.read().decode(charset, errors="replace")
            time.sleep(delay)  # polite delay between requests
            return body
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
            time.sleep(min(2 ** attempt, 5))
    raise RuntimeError(f"failed to fetch {url}: {last}")


class CatalogueParser(HTMLParser):
    """Extract product cards from a catalogue page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.books: list[dict] = []
        self._current: dict | None = None
        self._in_title = False
        self._in_price = False
        self._in_availability = False
        self._capture: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "article" and "product_pod" in classes:
            self._current = {}
        elif self._current is not None and tag == "a" and a.get("title"):
            # The h3 link holds the full title as a title attribute.
            self._current.setdefault("title", a["title"])
            if a.get("href"):
                self._current["href"] = a["href"]
            self._in_title = True
        elif self._current is not None and tag == "p" and "price_color" in classes:
            self._in_price = True
            self._capture = []
        elif self._current is not None and tag == "p" and "star-rating" in classes:
            word = next((c for c in classes if c in RATING_WORDS), None)
            if word:
                self._current["rating"] = RATING_WORDS[word]
        elif self._current is not None and tag == "p" and "availability" in classes:
            self._in_availability = True
            self._capture = []
        elif self._current is not None and tag == "h3":
            self._in_h3 = True
        elif self._current is not None and tag == "a" and getattr(self, "_in_h3", False):
            href = a.get("href")
            if href:
                self._current["href"] = href

    def handle_endtag(self, tag):
        if tag == "p" and self._in_price:
            self._current["price"] = "".join(self._capture).strip()
            self._in_price = False
        elif tag == "p" and self._in_availability:
            self._current["availability"] = " ".join("".join(self._capture).split())
            self._in_availability = False
        elif tag == "h3":
            self._in_h3 = False
        elif tag == "article" and self._current is not None:
            if self._current.get("href") and self._current.get("title"):
                self.books.append(self._current)
            self._current = None

    def handle_data(self, data):
        if self._in_price or self._in_availability:
            self._capture.append(data)


class CategoryParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._crumbs: list[str] = []
        self._in_breadcrumb = False
        self._in_li_a = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "ul" and "breadcrumb" in classes:
            self._in_breadcrumb = True
        elif self._in_breadcrumb and tag == "a":
            self._in_li_a = True
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "a" and self._in_li_a:
            text = "".join(self._buf).strip()
            if text:
                self._crumbs.append(text)
            self._in_li_a = False
        elif tag == "ul" and self._in_breadcrumb:
            self._in_breadcrumb = False

    def handle_data(self, data):
        if self._in_li_a:
            self._buf.append(data)

    @property
    def category(self) -> str:
        # Home > Books > <Category>
        return self._crumbs[2] if len(self._crumbs) >= 3 else (self._crumbs[-1] if self._crumbs else "")


def absolute_url(href: str) -> str:
    href = href.split("?")[0]
    if href.startswith("../../"):
        return CATALOGUE + href.replace("../../", "", 1)
    if href.startswith("../"):
        return CATALOGUE + href.replace("../", "", 1)
    if href.startswith("http"):
        return href
    return CATALOGUE + href.lstrip("./")


def scrape(out_path: str, max_pages: int | None = None, delay: float = 0.05) -> int:
    rows: list[dict] = []
    page = 1
    while page <= 50:
        if max_pages and page > max_pages:
            break
        url = f"{CATALOGUE}page-{page}.html" if page > 1 else CATALOGUE + "page-1.html"
        try:
            html = fetch(url, delay=delay)
        except RuntimeError as exc:
            print(f"stop at page {page}: {exc}", file=sys.stderr)
            break
        parser = CatalogueParser()
        parser.feed(html)
        if not parser.books:
            break
        for book in parser.books:
            detail_url = absolute_url(book["href"])
            cat = CategoryParser()
            cat.feed(fetch(detail_url, delay=delay))
            book["category"] = cat.category
            book["url"] = detail_url
            rows.append(book)
        print(f"page {page}: {len(parser.books)} books, total {len(rows)}", flush=True)
        page += 1

    if not rows:
        raise SystemExit("no books parsed")

    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh, fieldnames=["title", "price", "rating", "availability", "category", "url"]
        )
        writer.writeheader()
        writer.writerows(
            {
                "title": r.get("title", ""),
                "price": r.get("price", ""),
                "rating": r.get("rating", ""),
                "availability": r.get("availability", ""),
                "category": r.get("category", ""),
                "url": r.get("url", ""),
            }
            for r in rows
        )
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="books.csv")
    ap.add_argument("--max-pages", type=int, default=None, help="limit pages (smoke test)")
    ap.add_argument("--delay", type=float, default=0.05, help="seconds between requests")
    args = ap.parse_args()
    n = scrape(args.out, args.max_pages, args.delay)
    print(f"wrote {n} books to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
