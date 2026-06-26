"""
story-scraper — CLI entry point.

Usage examples
--------------
# Scrape everything (all sources, default output dir)
python main.py

# Scrape only Japanese (Aozora Bunko), first 100 works
python main.py --source aozora --limit 100

# Scrape only Bengali (Galpopath), custom output dir
python main.py --source galpopath --output /data/corpus

# Test run: 5 stories each, fast
python main.py --limit 5 --delay 0.2
"""

import argparse
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows (Bengali/Japanese characters in progress lines)
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ('utf-8', 'utf-8-sig'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from config import AOZORA_DELAY, BENGALI_DIR, GALPOPATH_DELAY, JAPANESE_DIR
from scrapers import aozora, galpopath


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Scrape Japanese (Aozora Bunko) and Bengali (Galpopath) stories.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        '--source',
        choices=['aozora', 'galpopath', 'all'],
        default='all',
        help='Which source to scrape (default: all)',
    )
    parser.add_argument(
        '--output',
        type=Path,
        default=None,
        help='Root output directory (default: ./output)',
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        metavar='N',
        help='Max stories per source — handy for test runs',
    )
    parser.add_argument(
        '--delay',
        type=float,
        default=None,
        metavar='SEC',
        help='Override seconds between requests (default: per-source value from config)',
    )
    args = parser.parse_args()

    # Resolve output directories
    if args.output:
        ja_dir = args.output / 'japanese'
        bn_dir = args.output / 'bengali'
    else:
        ja_dir = JAPANESE_DIR
        bn_dir = BENGALI_DIR

    run_aozora   = args.source in ('aozora', 'all')
    run_galpopath = args.source in ('galpopath', 'all')

    if run_aozora:
        print('\n' + '=' * 60)
        print('  Aozora Bunko — Japanese literature (public domain)')
        print('=' * 60)
        aozora.scrape(
            ja_dir,
            limit=args.limit,
            delay=args.delay if args.delay is not None else AOZORA_DELAY,
        )

    if run_galpopath:
        print('\n' + '=' * 60)
        print('  Galpopath — Bengali short stories')
        print('=' * 60)
        galpopath.scrape(
            bn_dir,
            limit=args.limit,
            delay=args.delay if args.delay is not None else GALPOPATH_DELAY,
        )

    print('\nAll done.')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nInterrupted.')
        sys.exit(0)
