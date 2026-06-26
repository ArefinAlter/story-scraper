# story-scraper

A small, polite scraper that builds a **bilingual literary corpus** for AI / ML / NLP work:

| Language | Source | Notes |
|----------|--------|-------|
| Japanese (`ja`) | [Aozora Bunko](https://www.aozora.gr.jp/) | Public-domain literature. **Original Japanese works only** — translations of foreign literature are excluded. |
| Bengali (`bn`) | [Galpopath (গল্পপাঠ)](https://www.galpopath.com/p/blog-page_79.html) | Bengali short stories, grouped by author. |

Output is plain **UTF-8 `.txt`** — the most NLP-friendly format for prose (no markup noise). Each file has a small metadata header separated from the body by `---`, so the text is trivially recoverable.

## Output layout

```
output/
├── japanese/
│   └── {Author Romaji}/
│       └── {work_id}_{title}.txt
└── bengali/
    └── {Author Name}/
        └── {slug}_{title}.txt
```

Example file:

```
title: 一片の石
author: 会津　八一
author_romaji: Yaichi Aizu
source: https://www.aozora.gr.jp/cards/001245/files/46511_ruby_25555.zip
language: ja
---
人間が石にたよるやうになつて、もうよほど久しいことであるのに……
```

To strip the header during preprocessing, split each file once on the first line containing only `---` and keep the second half.

## Installation

Requires Python 3.10+.

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Scrape everything (both sources, into ./output)
python main.py

# Japanese only (Aozora Bunko)
python main.py --source aozora

# Bengali only (Galpopath)
python main.py --source galpopath

# Quick test run: 5 stories per source, fast
python main.py --limit 5 --delay 0.2

# Custom output root
python main.py --output /data/corpus
```

| Flag | Default | Description |
|------|---------|-------------|
| `--source` | `all` | `aozora`, `galpopath`, or `all` |
| `--output` | `./output` | Root output directory |
| `--limit N` | none | Max stories per source (handy for testing) |
| `--delay SEC` | per-source | Seconds between HTTP requests |

Runs are **resumable**: files that already exist on disk are skipped, so you can stop and restart at any time.

## How it works

### Aozora Bunko (`scrapers/aozora.py`)

1. Downloads the master index (`list_person_all_extended_utf8.zip`, ~19k rows).
2. Aggregates each work's credited people (author / translator / editor) and keeps a work only when it is:
   - public domain (`作品著作権フラグ == なし`),
   - has a plain-text download, and
   - is an **original Japanese work** — see exclusion rule below.
3. Downloads each work's zip, decodes ShiftJIS/cp932 → UTF-8, strips ruby readings (`《…》`), pipe delimiters (`｜`), and layout directives (`［＃…］`), then saves.

**Translation exclusion.** A work is treated as a translation (and dropped) when either:
- any credited person has the **translator** role (`役割フラグ == 翻訳者`), or
- its **original title** (`原題`) contains Latin letters (a foreign-language original).

This removes ~747 translated works (Maupassant, Poe, Washington Irving, …) while keeping ~16,586 Japanese originals — including the few Japanese works that were merely retitled (whose `原題` is itself Japanese).

### Galpopath (`scrapers/galpopath.py`)

1. Fetches the index page and walks the DOM, tracking the current author heading and collecting story links beneath it (~1,800 stories).
2. For each story page, extracts the title/author from the `<h1>`, isolates the Blogger content container, removes share/comment/widget noise, and extracts clean text.

Text normalisation for both sources lives in `utils/cleaner.py` (NFC normalisation, whitespace collapsing, blank-line squashing).

## Project structure

```
story-scraper/
├── main.py              # CLI entry point
├── config.py            # URLs, output dirs, HTTP settings
├── requirements.txt
├── scrapers/
│   ├── aozora.py        # Japanese (Aozora Bunko)
│   └── galpopath.py     # Bengali (Galpopath)
└── utils/
    └── cleaner.py       # shared text cleaning + filename sanitising
```

## Notes & etiquette

- A descriptive `User-Agent` and per-request delays are used to crawl politely. Please keep delays reasonable.
- The `output/` corpus is **git-ignored** — only the scraper code is tracked. Track or distribute the corpus separately if needed.
- Aozora Bunko content is public domain; Galpopath content remains under its respective authors' rights. Use scraped text responsibly and in line with each source's terms.
