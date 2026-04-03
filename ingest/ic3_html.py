"""
ingest/ic3_html.py — IC3 State HTML Report ingester

Parses all IC3 annual state HTML reports (2016–2024) stored in:
    downloads/IC3_HTML_Reports/{year}/*.html

Outputs two source-faithful raw CSVs:
    output/raw/ic3_crime_types.csv   — one row per state/year/crime_type
    output/raw/ic3_age.csv           — one row per state/year/age_range

Column names match the source HTML table headers exactly.
All normalization (type conversion, column renames) happens in normalize.py.

Usage:
    python3 ingest/ic3_html.py
    python3 ingest/ic3_html.py --year 2024         # single year
    python3 ingest/ic3_html.py --dry-run           # print row counts, don't save
"""

import argparse
import os
import re
import sys
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

ROOT      = Path(__file__).resolve().parent.parent
HTML_BASE = ROOT / "downloads" / "IC3_HTML_Reports"
OUT_RAW   = ROOT / "output" / "raw"

YEARS = list(range(2016, 2025))

# Footnote rows to exclude from crime type tables
EXCLUDE_PATTERNS = [
    r"^\*",          # "Descriptors*" and footnote text
    r"^These\b",     # footnote continuation rows
]

# ---------------------------------------------------------------------------
# State name → two-letter abbreviation
# ---------------------------------------------------------------------------
STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "American Samoa": "AS",
    "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
    "Guam": "GU", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY",
    "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
    "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Northern Mariana Islands": "MP",
    "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Puerto Rico": "PR", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
    "Texas": "TX", "US Minor Outlying Islands": "UM",
    "Utah": "UT", "Vermont": "VT", "Virgin Islands": "VI",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_state_name(soup: BeautifulSoup) -> str:
    """Extract state name from page title: '2023 Alabama IC3 Annual Report' → 'Alabama'."""
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    m = re.match(r"^\d{4}\s+(.+?)\s+IC3", title)
    return m.group(1) if m else ""


def is_excluded(crime_type: str) -> bool:
    return any(re.match(pat, crime_type) for pat in EXCLUDE_PATTERNS)


def parse_two_column_table(table) -> list[tuple[str, str]]:
    """
    IC3 crime type tables have a two-across layout:
        [crime_type_A, value_A, crime_type_B, value_B]
    Returns a flat list of (crime_type, value) tuples, skipping header row.
    """
    rows = table.find_all("tr")
    pairs = []
    for row in rows[1:]:  # skip header
        cells = [td.get_text(strip=True) for td in row.find_all("td")]
        if len(cells) >= 2:
            ct_a, val_a = cells[0], cells[1]
            if ct_a and not is_excluded(ct_a):
                pairs.append((ct_a, val_a))
        if len(cells) >= 4:
            ct_b, val_b = cells[2], cells[3]
            if ct_b and not is_excluded(ct_b):
                pairs.append((ct_b, val_b))
    return pairs


def parse_age_table(table) -> list[dict]:
    """
    Age table: Age Range is in <th scope="row">, Count and Amount Loss in <td>.
    Header row is in <thead>, data rows in <tbody>.
    """
    records = []
    for row in table.find_all("tr"):
        # Skip header rows (all-th rows)
        cells = row.find_all(["th", "td"])
        if not cells or all(c.name == "th" and c.get("scope") == "col" for c in cells):
            continue
        values = [c.get_text(strip=True) for c in cells]
        if len(values) >= 3 and values[0]:
            records.append({
                "Age Range":   values[0],
                "Count":       values[1],
                "Amount Loss": values[2],
            })
    return records


def parse_file(filepath: Path, year: int) -> tuple[list[dict], list[dict]]:
    """
    Parse one state HTML file.
    Returns (crime_type_rows, age_rows).
    """
    soup = BeautifulSoup(filepath.read_text(encoding="utf-8", errors="replace"), "lxml")
    state_name = extract_state_name(soup)
    if not state_name:
        print(f"  [warn] Could not extract state name from {filepath.name}", file=sys.stderr)
        return [], []

    state_abbr = STATE_ABBR.get(state_name, "")
    tables = soup.find_all("table")

    if len(tables) < 5:
        print(f"  [warn] {state_name} {year}: only {len(tables)} tables found", file=sys.stderr)
        return [], []

    # Tables 0–3: crime type data
    table_labels = [
        "Victim Count",
        "Victim Loss Amount",
        "Subject Count",
        "Subject Loss Amount",
    ]

    # Build crime_type rows: one row per crime_type with all 4 metrics
    crime_dict: dict[str, dict] = {}
    for i, label in enumerate(table_labels):
        for crime_type, value in parse_two_column_table(tables[i]):
            if crime_type not in crime_dict:
                crime_dict[crime_type] = {
                    "state":        state_name,
                    "state_abbr":   state_abbr,
                    "year":         year,
                    "Crime Type":   crime_type,
                    "Victim Count":          "",
                    "Victim Loss Amount":    "",
                    "Subject Count":         "",
                    "Subject Loss Amount":   "",
                }
            crime_dict[crime_type][label] = value

    crime_rows = list(crime_dict.values())

    # Table 4: age data
    age_rows = []
    for rec in parse_age_table(tables[4]):
        age_rows.append({
            "state":      state_name,
            "state_abbr": state_abbr,
            "year":       year,
            **rec,
        })

    return crime_rows, age_rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="IC3 state HTML report ingester")
    ap.add_argument("--year", type=int, help="Process a single year only")
    ap.add_argument("--dry-run", action="store_true", help="Print counts without saving")
    args = ap.parse_args()

    years = [args.year] if args.year else YEARS

    all_crime: list[dict] = []
    all_age:   list[dict] = []

    for year in years:
        year_dir = HTML_BASE / str(year)
        if not year_dir.exists():
            print(f"[skip] {year}: directory not found")
            continue

        html_files = sorted(f for f in year_dir.iterdir() if f.suffix == ".html")
        print(f"[{year}] {len(html_files)} files")

        for fpath in html_files:
            crime_rows, age_rows = parse_file(fpath, year)
            all_crime.extend(crime_rows)
            all_age.extend(age_rows)

    # Summary
    print(f"\nTotal crime type rows: {len(all_crime):,}")
    print(f"Total age rows:        {len(all_age):,}")

    if args.dry_run:
        print("[dry-run] Not saving.")
        return

    OUT_RAW.mkdir(parents=True, exist_ok=True)

    crime_df = pd.DataFrame(all_crime)
    age_df   = pd.DataFrame(all_age)

    crime_path = OUT_RAW / "ic3_crime_types.csv"
    age_path   = OUT_RAW / "ic3_age.csv"

    crime_df.to_csv(crime_path, index=False, encoding="utf-8")
    age_df.to_csv(age_path,   index=False, encoding="utf-8")

    print(f"\nSaved: {crime_path}  ({len(crime_df):,} rows)")
    print(f"Saved: {age_path}  ({len(age_df):,} rows)")


if __name__ == "__main__":
    main()
