"""
Galpopath scraper (Bengali short stories — গল্পপাঠ).

Source index
------------
https://www.galpopath.com/p/blog-page_79.html

The index page lists hundreds of stories grouped by author.  Each author
section starts with a bold heading like "অচিন্ত্যকুমার সেনগুপ্ত'র গল্প:"
followed by links to individual story pages (Blogger posts).

Output layout
-------------
output/bengali/{Author_Name}/{slug}_{title}.txt

Each .txt file starts with a metadata header separated from the body by "---":

    title: ঘর কইনু বাহির
    author: অচিন্ত্যকুমার সেনগুপ্ত
    source: https://www.galpopath.com/2019/01/blog-post_3.html
    language: bn
    ---
    [story text]
"""

import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from tqdm import tqdm

from config import GALPOPATH_DELAY, GALPOPATH_INDEX_URL, REQUEST_TIMEOUT, USER_AGENT
from utils.cleaner import clean_html_text, sanitize_filename


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

# Strips leading Bengali/ASCII numerals + punctuation from link text: "১. শিরোনাম" → "শিরোনাম"
_LEAD_NUM = re.compile(r'^[\d০-৯]+[\.।\)\s]+\s*')

# Strips the "র গল্প" / "'র গল্প" suffix to get bare author name
_AUTHOR_SUFFIX = re.compile(r"[’'']?\s*র\s+গল্প.*$")

# h1 pattern: "Author'র গল্প : Title"  →  split on the middle " : "
_H1_SPLIT = re.compile(r"\s+:\s+", flags=re.UNICODE)

# Galpopath story URL pattern (to validate links)
_STORY_URL = re.compile(r'galpopath\.com/\d{4}/\d{2}/')


# ---------------------------------------------------------------------------
# Index parsing
# ---------------------------------------------------------------------------

def _parse_index(html: str) -> list[dict]:
    """
    Walk the index page DOM and return a list of
    {'url': str, 'title': str, 'author': str}.
    """
    soup = BeautifulSoup(html, 'lxml')

    # Blogger static-page body is usually in one of these containers
    container = (
        soup.find('div', class_=re.compile(r'post-body'))
        or soup.find('div', class_=re.compile(r'entry-content'))
        or soup.find('article')
        or soup.body
    )

    stories: list[dict] = []
    current_author: str = ''

    # Iterate over *every* descendant node (depth-first order)
    for node in container.descendants:
        if isinstance(node, NavigableString):
            continue
        if not isinstance(node, Tag):
            continue

        tag = node.name

        # --- Detect author-section header (bold text containing "গল্প") ---
        if tag in ('b', 'strong'):
            # Make sure it's not a child of an <a> tag
            if node.find('a'):
                continue
            text = node.get_text(strip=True)
            if 'গল্প' in text:
                current_author = _AUTHOR_SUFFIX.sub('', text).strip()
            continue

        # --- Detect story links ---
        if tag == 'a':
            href = node.get('href', '')
            if not _STORY_URL.search(href):
                continue
            title = _LEAD_NUM.sub('', node.get_text(strip=True))
            if title and current_author:
                stories.append({
                    'url': href,
                    'title': title,
                    'author': current_author,
                })

    return stories


# ---------------------------------------------------------------------------
# Per-story extraction
# ---------------------------------------------------------------------------

# CSS class patterns for Blogger content containers
_CONTENT_CLASSES = re.compile(r'post-body|entry-content')

# Tags / classes to strip before extracting text
_NOISE_CLASSES = re.compile(r'share|social|comment|label|tag|widget|nav|related', re.I)


def _extract_story(html: str, url: str, fallback_author: str, fallback_title: str) -> dict:
    """
    Parse a single Galpopath story page and return a dict with keys:
    title, author, text.
    """
    soup = BeautifulSoup(html, 'lxml')

    # --- Title & author from h1 ---
    h1 = soup.find('h1')
    h1_text = h1.get_text(strip=True) if h1 else ''

    if _H1_SPLIT.search(h1_text) and 'গল্প' in h1_text:
        # "লেখক'র গল্প : শিরোনাম"
        parts = _H1_SPLIT.split(h1_text, maxsplit=1)
        raw_author = _AUTHOR_SUFFIX.sub('', parts[0]).strip()
        title = parts[1].strip() if len(parts) > 1 else fallback_title
        author = raw_author or fallback_author
    else:
        title = h1_text or fallback_title
        author = fallback_author

    # --- Main content container ---
    body_div = (
        soup.find('div', class_=_CONTENT_CLASSES)
        or soup.find('div', {'itemprop': 'articleBody'})
        or soup.find('article')
    )

    if body_div is None:
        return {'title': title, 'author': author, 'text': ''}

    # Collect noise elements first, then decompose — avoids mutating the tree
    # while iterating over it (which leaves dangling None elements).
    _NOISE_TAGS = {'script', 'style', 'iframe', 'noscript'}
    to_remove = []
    for el in body_div.find_all(True):
        if el is None:
            continue
        try:
            el_classes = ' '.join(el.get('class') or [])
        except AttributeError:
            continue
        if el.name in _NOISE_TAGS or _NOISE_CLASSES.search(el_classes):
            to_remove.append(el)
    for el in to_remove:
        try:
            el.decompose()
        except Exception:
            pass

    text = body_div.get_text(separator='\n')
    text = clean_html_text(text)

    return {'title': title, 'author': author, 'text': text}


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def scrape(
    output_dir: Path,
    *,
    limit: int | None = None,
    delay: float = GALPOPATH_DELAY,
) -> None:
    """
    Scrape Galpopath stories and write cleaned .txt files to *output_dir*.

    Parameters
    ----------
    output_dir : Path
        Root directory for Bengali output (e.g. ``output/bengali``).
    limit : int, optional
        Cap the number of stories processed (useful for testing).
    delay : float
        Seconds to sleep between HTTP requests.
    """
    session = requests.Session()
    session.headers['User-Agent'] = USER_AGENT

    print("Fetching Galpopath story index …")
    resp = session.get(GALPOPATH_INDEX_URL, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    resp.encoding = 'utf-8'

    stories = _parse_index(resp.text)
    print(f"  → {len(stories):,} stories found in index")

    if limit is not None:
        stories = stories[:limit]

    output_dir.mkdir(parents=True, exist_ok=True)

    saved = skipped = errors = 0

    for entry in tqdm(stories, desc="Galpopath", unit="story"):
        url    = entry['url']
        author = entry['author']
        title  = entry['title']

        author_dir = output_dir / sanitize_filename(author)
        author_dir.mkdir(parents=True, exist_ok=True)

        # Use the URL slug as a stable, unique file prefix
        slug = url.rstrip('/').split('/')[-1].replace('.html', '')
        out_path = author_dir / f"{slug}_{sanitize_filename(title)}.txt"

        if out_path.exists():
            skipped += 1
            continue

        try:
            r = session.get(url, timeout=REQUEST_TIMEOUT)
            r.raise_for_status()
            r.encoding = 'utf-8'
        except requests.RequestException as exc:
            print(f"\n    ✗ {url}: {exc}")
            errors += 1
            time.sleep(delay)
            continue

        data = _extract_story(r.text, url, author, title)

        if not data['text'].strip():
            print(f"\n    ✗ Empty body: {url}")
            errors += 1
            time.sleep(delay)
            continue

        header = (
            f"title: {data['title']}\n"
            f"author: {data['author']}\n"
            f"source: {url}\n"
            f"language: bn\n"
            f"---\n"
        )
        out_path.write_text(header + data['text'], encoding='utf-8')
        saved += 1

        time.sleep(delay)

    print(
        f"\nGalpopath done — saved: {saved:,}  skipped (already exist): {skipped:,}  "
        f"errors: {errors:,}"
    )
