"""Text cleaning utilities for both Aozora Bunko and Galpopath corpora."""

import re
import unicodedata


# ---------------------------------------------------------------------------
# Aozora Bunko (Japanese)
# ---------------------------------------------------------------------------

# Long dash-only lines used as separators (Aozora uses 55-char rows of hyphens)
_AOZORA_DASH = re.compile(r'^-{10,}$')

# Ruby annotations:  漢字《かんじ》 → keep 漢字
_RUBY = re.compile(r'《[^》]*》')

# Pipe ruby delimiter: ｜漢字《…》 → remove ｜ (《…》 already removed above)
_PIPE = re.compile(r'｜')

# Aozora layout / annotation directives: ［＃…］
_CONTROL = re.compile(r'［＃[^］]*］')

# Gaiji (unrenderable glyph) markers: ※［＃…］
_GAIJI = re.compile(r'※［＃[^］]*］')

# Aozora "legend" section marker (inside the dashes)
_LEGEND_MARKER = re.compile(r'^【.*】$')


def _find_body_bounds(lines: list[str]) -> tuple[int, int]:
    """
    Return (start, end) line indices for the story body.

    Aozora files typically look like:

        [title / author]
        --------  ← first separator (may be part of symbol legend)
        [legend explaining 《》 etc.]
        --------  ← end of legend / start of body
        [story text]
        --------  ← start of footer (optional)
        [source / proofreader credits]
        --------  ← end of footer (optional)

    Strategy: collect all long dash-line positions, then:
    - body starts after the *last* dash-line in the first half of the file
    - body ends at the *first* dash-line in the second half of the file
    """
    n = len(lines)
    dashes = [i for i, l in enumerate(lines) if _AOZORA_DASH.match(l.strip())]

    if not dashes:
        return 0, n

    mid = n // 2
    head_dashes = [i for i in dashes if i < mid]
    tail_dashes = [i for i in dashes if i >= mid]

    start = (head_dashes[-1] + 1) if head_dashes else 0
    end = tail_dashes[0] if tail_dashes else n

    return start, end


def clean_aozora_text(raw: str) -> str:
    """
    Convert raw Aozora Bunko ShiftJIS-decoded text to clean UTF-8 prose.

    Steps:
    1. Normalise line endings.
    2. Locate story body between separator lines (skips the symbol legend
       and the bibliographic footer).
    3. Strip ruby readings, pipe delimiters, and control codes.
    4. Collapse excessive blank lines.
    """
    text = raw.replace('\r\n', '\n').replace('\r', '\n')
    lines = text.split('\n')

    start, end = _find_body_bounds(lines)
    body = '\n'.join(lines[start:end])

    body = _GAIJI.sub('', body)       # ※［＃…］  → remove entirely
    body = _CONTROL.sub('', body)     # ［＃…］   → remove
    body = _RUBY.sub('', body)        # 《reading》 → remove
    body = _PIPE.sub('', body)        # ｜          → remove

    # Collapse 3+ consecutive blank lines into 2
    body = re.sub(r'\n{3,}', '\n\n', body)

    return body.strip()


# ---------------------------------------------------------------------------
# General HTML / Galpopath (Bengali)
# ---------------------------------------------------------------------------

def clean_html_text(text: str) -> str:
    """Normalise plain text that was extracted from HTML via .get_text()."""
    text = unicodedata.normalize('NFC', text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    # Collapse multiple spaces/tabs within a line to a single space
    text = re.sub(r'[ \t]+', ' ', text)
    # Strip trailing whitespace on each line
    text = '\n'.join(line.rstrip() for line in text.split('\n'))
    # Collapse 3+ blank lines → 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


# ---------------------------------------------------------------------------
# Filename helpers
# ---------------------------------------------------------------------------

_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Return a filesystem-safe version of *name*."""
    name = unicodedata.normalize('NFC', name)
    name = _UNSAFE.sub('_', name)
    name = name.strip('. ')
    return (name[:max_len] or '_')
