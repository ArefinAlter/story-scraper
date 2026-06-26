from pathlib import Path

# --- Source URLs ---
AOZORA_CSV_URL = "https://www.aozora.gr.jp/index_pages/list_person_all_extended_utf8.zip"
GALPOPATH_INDEX_URL = "https://www.galpopath.com/p/blog-page_79.html"

# --- Output ---
OUTPUT_DIR = Path("output")
JAPANESE_DIR = OUTPUT_DIR / "japanese"
BENGALI_DIR = OUTPUT_DIR / "bengali"

# --- HTTP ---
USER_AGENT = "story-scraper/1.0 (NLP corpus builder; non-commercial)"
REQUEST_TIMEOUT = 30       # seconds
AOZORA_DELAY = 0.5         # Aozora asks for polite crawling
GALPOPATH_DELAY = 1.0
