#!/usr/bin/env python3

import sys
from .scraper import Scraper

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python -m scraper <output_csv_file>")
        print("Example: python -m scraper data/sample.csv")
        sys.exit(1)
    
    output_file = sys.argv[1]
    scraper = Scraper(output_file)
    scraper.run()