# books.toscrape.com → CSV

Scrapes every book on [books.toscrape.com](https://books.toscrape.com/) and
writes a CSV with **title, price, rating, availability, category, url**.

## Requirements

Python 3.9+. Nothing else — the scraper uses only the standard library.

## Run

```bash
python3 scrape_books.py --out books.csv
```

Expected output ends with:

```
page 50: 20 books, total 1000
wrote 1000 books to books.csv
```

Useful flags:

| Flag | Purpose |
|---|---|
| `--out PATH` | output CSV path (default `books.csv`) |
| `--max-pages N` | scrape only the first N catalogue pages (smoke test) |
| `--delay SEC` | polite delay between requests (default `0.05`) |

## What it does

1. Walks the 50 catalogue pages (`/catalogue/page-N.html`).
2. Reads title, price, star rating and availability from each product card.
3. Fetches each book's detail page once to read its category from the
   breadcrumb (`Home > Books > <Category>`).
4. Sleeps between every request (polite by default) and retries failed
   requests with a small backoff.
5. Writes the CSV with a header row.

## Output sample

```csv
title,price,rating,availability,category,url
A Light in the Attic,£51.77,3,In stock,Poetry,https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html
Tipping the Velvet,£53.74,1,In stock,Historical Fiction,https://books.toscrape.com/catalogue/tipping-the-velvet_999/index.html
```

## Notes

- The site has exactly 1,000 books across 50 pages (20 per page).
- No login, no JavaScript, no third-party dependencies.
- Please keep the delay at or above the default when re-running.
