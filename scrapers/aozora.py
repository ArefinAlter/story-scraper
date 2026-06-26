"""
Aozora Bunko scraper (Japanese literature, public domain).

Workflow
--------
1. Download the master CSV index (~2 MB zip, ~19 000 rows).
2. Filter to works that are:
   - public domain (作品著作権フラグ == "なし")
   - have a plain-text zip download URL (テキストファイルURL)
   - original Japanese works — NOT translations of foreign literature.
     A work is treated as a translation (and excluded) when either:
       * any of its credited people has the 翻訳者 (translator) role, or
       * its 原題 (original title) field contains Latin letters, i.e. the
         work originally had a foreign-language title.
     This keeps Japanese authors' own writing while dropping translated
     foreign works (Maupassant, Poe, "ALADDIN", etc.).
3. For each work, download the zip, decode ShiftJIS → UTF-8, clean, save.

Output layout
-------------
output/japanese/{Author_Romaji}/{work_id}_{title}.txt

Each .txt file starts with a 5-line metadata header separated from the
story body by "---" so it can be trivially stripped during NLP preprocessing:

    title: 銀河鉄道の夜
    author: 宮沢 賢治
    author_romaji: Kenji Miyazawa
    source: https://www.aozora.gr.jp/cards/000081/files/43737_ruby_19028.zip
    language: ja
    ---
    [story text]
"""

import csv
import io
import re
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import requests
from tqdm import tqdm

from config import AOZORA_CSV_URL, AOZORA_DELAY, REQUEST_TIMEOUT, USER_AGENT
from utils.cleaner import clean_aozora_text, sanitize_filename


# A 原題 (original title) containing Latin letters signals a foreign-language
# original, i.e. the work is a translation rather than a Japanese original.
_LATIN = re.compile(r'[A-Za-z]')


def _cell(row: dict, key: str) -> str:
    """Safely read a CSV cell, tolerating short/malformed rows (None values)."""
    return (row.get(key) or '').strip()


# ---------------------------------------------------------------------------
# Index parsing
# ---------------------------------------------------------------------------

def _load_csv(session: requests.Session) -> list[dict]:
    """
    Download and parse the Aozora master CSV.

    Each work spans one or more rows (one per credited person: author,
    translator, editor …).  We aggregate the role flags across all of a
    work's rows so translations can be detected, then return one row per
    work (the first / author row) for works that are:

    - public domain,
    - have a plain-text download URL, and
    - are original Japanese works (not translations).
    """
    print("Downloading Aozora Bunko master index …")
    resp = session.get(AOZORA_CSV_URL, timeout=60)
    resp.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_name = next(n for n in zf.namelist() if n.endswith('.csv'))
        with zf.open(csv_name) as fh:
            content = fh.read().decode('utf-8-sig')

    reader = csv.DictReader(io.StringIO(content))

    first_row: dict[str, dict] = {}        # work_id -> author/metadata row
    roles: dict[str, set[str]] = defaultdict(set)
    orig_title: dict[str, str] = {}        # work_id -> 原題 (original title)

    for row in reader:
        work_id = _cell(row, '作品ID')
        if not work_id:
            continue

        roles[work_id].add(_cell(row, '役割フラグ'))

        ot = _cell(row, '原題')
        if ot and work_id not in orig_title:
            orig_title[work_id] = ot

        # Keep the first row encountered (the author row) for metadata
        if work_id not in first_row:
            first_row[work_id] = row

    works: list[dict] = []
    excluded_translations = 0

    for work_id, row in first_row.items():
        if not _cell(row, 'テキストファイルURL'):
            continue
        # Only works explicitly marked as public domain
        if _cell(row, '作品著作権フラグ') != 'なし':
            continue

        # --- Exclude translations of foreign literature ---
        if '翻訳者' in roles[work_id]:
            excluded_translations += 1
            continue
        ot = orig_title.get(work_id, '')
        if ot and _LATIN.search(ot):
            excluded_translations += 1
            continue

        works.append(row)

    print(f"  → excluded {excluded_translations:,} translated (non-Japanese) works")
    return works


# ---------------------------------------------------------------------------
# Per-work download
# ---------------------------------------------------------------------------

def _download_text(session: requests.Session, url: str) -> str | None:
    """Download a work's zip and return the decoded ShiftJIS text, or None."""
    try:
        resp = session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"    ✗ HTTP error: {exc}")
        return None

    try:
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            txt_name = next((n for n in zf.namelist() if n.endswith('.txt')), None)
            if txt_name is None:
                print("    ✗ No .txt inside zip")
                return None
            raw = zf.read(txt_name)
    except zipfile.BadZipFile:
        print("    ✗ Bad zip file")
        return None

    # Aozora distributes files in ShiftJIS (cp932 is the Windows superset)
    for enc in ('cp932', 'shift_jis', 'shift_jisx0213'):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue

    # Last resort: lossy decode
    return raw.decode('cp932', errors='replace')


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def scrape(
    output_dir: Path,
    *,
    limit: int | None = None,
    delay: float = AOZORA_DELAY,
) -> None:
    """
    Scrape Aozora Bunko works and write cleaned .txt files to *output_dir*.

    Parameters
    ----------
    output_dir : Path
        Root directory for output (e.g. ``output/japanese``).
    limit : int, optional
        Cap the number of works processed (useful for a quick test run).
    delay : float
        Seconds to sleep between HTTP requests.
    """
    session = requests.Session()
    session.headers['User-Agent'] = USER_AGENT

    works = _load_csv(session)
    print(f"  → {len(works):,} public-domain works with text files found")

    if limit is not None:
        works = works[:limit]

    output_dir.mkdir(parents=True, exist_ok=True)

    saved = skipped = errors = 0

    for work in tqdm(works, desc="Aozora", unit="work"):
        work_id   = _cell(work, '作品ID')
        title     = _cell(work, '作品名')
        surname   = _cell(work, '姓')
        given     = _cell(work, '名')
        sur_rom   = _cell(work, '姓ローマ字')
        giv_rom   = _cell(work, '名ローマ字')
        text_url  = _cell(work, 'テキストファイルURL')

        author_ja  = f"{surname}　{given}".strip()   # full-width space
        # Romaji: "GivenName Surname" — Western order for directory names
        author_rom = f"{giv_rom} {sur_rom}".strip() if sur_rom else author_ja

        author_dir = output_dir / sanitize_filename(author_rom)
        author_dir.mkdir(parents=True, exist_ok=True)

        safe_title = sanitize_filename(title)
        out_path   = author_dir / f"{work_id}_{safe_title}.txt"

        if out_path.exists():
            skipped += 1
            continue

        raw = _download_text(session, text_url)
        if raw is None:
            errors += 1
            time.sleep(delay)
            continue

        body = clean_aozora_text(raw)
        if not body:
            errors += 1
            time.sleep(delay)
            continue

        header = (
            f"title: {title}\n"
            f"author: {author_ja}\n"
            f"author_romaji: {author_rom}\n"
            f"source: {text_url}\n"
            f"language: ja\n"
            f"---\n"
        )
        out_path.write_text(header + body, encoding='utf-8')
        saved += 1

        time.sleep(delay)

    print(
        f"\nAozora done — saved: {saved:,}  skipped (already exist): {skipped:,}  "
        f"errors: {errors:,}"
    )
