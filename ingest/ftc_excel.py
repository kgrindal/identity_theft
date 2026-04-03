"""
ingest/ftc_excel.py — FTC Consumer Sentinel pre-2017 Excel ingester

Parses FTC Consumer Sentinel Data Book workbooks for 2009–2016.
Each year is an .xls (2009–2011) or .xlsx (2012–2016) file with one
sheet per report page.

Key sheets extracted:
  IDT TYPES  — per-state breakdown of identity theft by type
      2009–2010: 'Pg 17-68'    (ncols=10, IDT starts col 6)
      2011:      'pg 22-73'    (ncols=12, IDT starts col 7)
      2012–2015: 'pg 21-72'    (ncols similar, IDT col detected dynamically)
      2015:      'pg 22-72'    (same structure)
      2016:      'pg State_IDT' (separate IDT-only sheet, different layout)

  RANKINGS   — state IDT total complaints, rank, per-100K
      2009:      'Pg 14'       (IDT at cols 7-10 in a left/right two-table layout)
      2010–2015: 'pg 15' or 'Pg 15'  (same two-table layout)
      2016:      'page 15 IDT_JBL'   (simple single-table)

Column name variations in theft type labels across years are left for
normalize.py / config/ftc_mappings.py to resolve.

Outputs appended to (replacing prior Excel-year rows in):
    output/raw/ftc_state_idt_by_type.csv
    output/raw/ftc_state_rankings_idt.csv

Usage:
    python3 ingest/ftc_excel.py
    python3 ingest/ftc_excel.py --dry-run
    python3 ingest/ftc_excel.py --year 2013
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import xlrd
import openpyxl

ROOT    = Path(__file__).resolve().parent.parent
FTC_DIR = ROOT / "downloads" / "FTC_Consumer_Sentinel"
OUT_RAW = ROOT / "output" / "raw"

# ---------------------------------------------------------------------------
# Year configuration
# ---------------------------------------------------------------------------

# (ranking_sheet_candidates, idt_type_sheet)
# Ranking candidates are tried in order; first match wins.
YEAR_CONFIG = {
    2009: (['Pg 14'],              'Pg 17-68'),
    2010: (['pg 14', 'Pg 14'],    'Pg 17-68'),
    2011: (['pg 15', 'Pg 15'],    'pg 22-73'),
    2012: (['pg 15', 'Pg 15'],    'pg 21-72'),
    2013: (['pg 15', 'Pg 15'],    'pg 21-72'),
    2014: (['pg 15', 'Pg 15'],    'pg 21-72'),
    2015: (['pg 15', 'Pg 15'],    'pg 22-72'),
    2016: (['page 15 IDT_JBL'],   'pg State_IDT'),
}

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
    "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virgin Islands": "VI",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY",
}

STATE_NAMES = set(STATE_ABBR.keys())


# ---------------------------------------------------------------------------
# Workbook loading (handles .xls and .xlsx transparently)
# ---------------------------------------------------------------------------

class Workbook:
    """Thin wrapper that reads xls or xlsx and returns sheet rows as lists of str."""

    def __init__(self, path: Path):
        self.path = path
        self._ext = path.suffix.lower()
        if self._ext == ".xls":
            self._wb = xlrd.open_workbook(str(path))
        else:
            self._wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)

    def sheet_names(self) -> list[str]:
        if self._ext == ".xls":
            return self._wb.sheet_names()
        return self._wb.sheetnames

    def rows(self, sheet_name: str) -> list[list[str]]:
        """Return all rows as list of string-cleaned cell values."""
        if self._ext == ".xls":
            ws = self._wb.sheet_by_name(sheet_name)
            result = []
            for i in range(ws.nrows):
                result.append([
                    str(ws.cell_value(i, j)).strip()
                    for j in range(ws.ncols)
                ])
            return result
        else:
            ws = self._wb[sheet_name]
            result = []
            for row in ws.iter_rows(values_only=True):
                result.append([
                    str(c).strip() if c is not None else ""
                    for c in row
                ])
            return result

    def has_sheet(self, name: str) -> bool:
        return name in self.sheet_names()

    def close(self):
        if self._ext == ".xlsx":
            self._wb.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cell(row: list[str], idx: int) -> str:
    return row[idx].strip() if idx < len(row) else ""


def _is_state(name: str) -> bool:
    return name in STATE_NAMES


def _extract_state_from_header(row: list[str]) -> str | None:
    """
    Handle 2015-style headers where state is embedded in text:
    'Top 10 Fraud ... Reported by Alabama Consumers'
    'Identity Theft Types Reported by Alabama Victims'
    """
    for cell in row:
        m = re.search(r"Reported by (.+?) (?:Consumers|Victims)", cell)
        if m:
            candidate = m.group(1).strip()
            if _is_state(candidate):
                return candidate
    return None


def _clean_count(val: str) -> str:
    """Strip commas/dollar signs; convert xlrd float integers '1404.0' → '1404'."""
    val = re.sub(r"[,$\s]", "", val)
    if re.match(r"^\d+\.0$", val):   # xlrd reads ints as floats
        val = val[:-2]
    return val


def _clean_pct(val: str) -> str:
    """Normalize percentage: float string or '<1%' → keep as-is."""
    val = val.strip()
    if not val or val in ("None", "-", ""):
        return ""
    # Convert float string (e.g. '0.293...') to something normalize.py can handle
    # Keep '<1%' for normalize.py to handle
    return val


# ---------------------------------------------------------------------------
# IDT type extraction: big combined sheet (2009–2015)
# ---------------------------------------------------------------------------

def detect_idt_col(rows: list[list[str]]) -> int | None:
    """
    Scan first 20 rows for a cell that is EXACTLY 'Identity Theft Type'
    (the per-state column header, not the section header
    'Identity Theft Types by Consumer State' which appears one column earlier).
    Returns that column index; the count column is immediately to the right.
    """
    for row in rows[:20]:
        for ci, cell in enumerate(row):
            if cell == "Identity Theft Type":
                return ci
    return None


def parse_idt_combined_sheet(rows: list[list[str]], year: int) -> list[dict]:
    """
    Parse IDT type data from the large combined state sheet (2009–2015).

    Layout per state block:
      - State header row: col 0 = state name, IDT header cols also present
      - Data rows: col 0 empty; IDT rank/type/count in detected columns
      - State separator: next state name in col 0

    Returns list of raw dicts for ftc_state_idt_by_type.csv.
    """
    type_col = detect_idt_col(rows)
    if type_col is None:
        print(f"  [warn] Could not detect IDT type column in combined sheet", file=sys.stderr)
        return []
    count_col = type_col + 1

    records = []
    current_state = None

    for row in rows:
        col0 = _cell(row, 0)
        type_val  = _cell(row, type_col)
        count_val = _cell(row, count_col)

        # State header row: col 0 has name (2009–2014) OR embedded in section title (2015)
        if _is_state(col0):
            current_state = col0
            continue
        extracted = _extract_state_from_header(row)
        if extracted:
            current_state = extracted
            continue

        # Skip header/title rows
        if not current_state:
            continue
        if type_val in ("Identity Theft Type", "Rank", ""):
            continue
        if "Identity Theft Type" in type_val or "Theft Types" in type_val:
            continue

        # Data row: need both type and count
        raw_count = _clean_count(count_val)
        if not type_val or not raw_count or not raw_count.isdigit():
            continue

        records.append({
            "State":                current_state,
            "Identity Theft Type":  type_val,
            "# of Reports":         raw_count,
            "Percentage":           "",           # pct at type_col+2 in some years; skip
            "year":                 year,
            "source_file":          f"ftc_excel_{year}",
        })

    return records


# ---------------------------------------------------------------------------
# IDT type extraction: 2016 separate sheet
# ---------------------------------------------------------------------------

def parse_idt_2016_sheet(rows: list[list[str]], year: int) -> list[dict]:
    """
    Parse 2016's 'pg State_IDT' sheet.

    Layout:
      State header row:  col 0 empty, col 1 = state name
      Column header row: col 0='Rank', col 1='Identity Theft Type', ...
      Data rows:         col 0=rank(int), col 1=theft_type, col 2=count, col 4=pct
      Blank rows between states.
    """
    records = []
    current_state = None

    for row in rows:
        col0 = _cell(row, 0)
        col1 = _cell(row, 1)

        # State header: col0 empty, col1 is a state name
        if not col0 and _is_state(col1):
            current_state = col1
            continue

        # Column header row
        if col0 == "Rank" and col1 == "Identity Theft Type":
            continue

        if not current_state:
            continue

        # Data row: col0 is a rank digit or empty (for "Other" / "Attempted")
        theft_type = col1
        count_val  = _cell(row, 2)
        pct_val    = _cell(row, 4)

        if not theft_type or theft_type in ("Identity Theft Type", ""):
            continue
        raw_count = _clean_count(count_val)
        if not raw_count:
            continue

        records.append({
            "State":                current_state,
            "Identity Theft Type":  theft_type,
            "# of Reports":         raw_count,
            "Percentage":           _clean_pct(pct_val),
            "year":                 year,
            "source_file":          f"ftc_excel_{year}",
        })

    return records


# ---------------------------------------------------------------------------
# Rankings extraction: two-table layout (2009–2015)
# ---------------------------------------------------------------------------

def parse_rankings_combined(rows: list[list[str]], year: int) -> list[dict]:
    """
    Extract IDT state rankings from the side-by-side fraud/IDT layout.

    The IDT section sits in the right half of the sheet.  We detect the
    'Victim State' column dynamically (same approach as IDT type detection).

    Layout (right half): Rank | Victim State | Per 100K | Complaints
    """
    # Find "Victim State" column
    state_col = None
    for row in rows[:6]:
        for ci, cell in enumerate(row):
            if "Victim State" in cell:
                state_col = ci
                break
        if state_col is not None:
            break

    if state_col is None:
        # Fallback: try col 8 (2009 layout)
        state_col = 8

    rank_col   = state_col - 1
    per100k_col = state_col + 1
    count_col  = state_col + 2

    records = []
    for row in rows:
        rank_val  = _cell(row, rank_col)
        state_val = _cell(row, state_col)
        per100k   = _cell(row, per100k_col)
        count_val = _cell(row, count_col)

        if not _is_state(state_val):
            continue
        raw_count = _clean_count(count_val)
        raw_per100k = per100k.strip()

        # Convert numeric rank
        try:
            rank_int = int(float(rank_val))
        except (ValueError, TypeError):
            rank_int = ""

        records.append({
            "Rank":                          rank_int,
            "State":                         state_val,
            "# of Reports per 100K Population": raw_per100k,
            "# of Reports":                  raw_count,
            "year":                          year,
            "source_file":                   f"ftc_excel_{year}",
        })

    return records


# ---------------------------------------------------------------------------
# Rankings extraction: 2016 simple layout
# ---------------------------------------------------------------------------

def parse_rankings_2016(rows: list[list[str]], year: int) -> list[dict]:
    """
    Parse 2016's 'page 15 IDT_JBL':
    col 0=Rank, col 1=Victim State, col 2=Per 100K, col 3=Complaints
    """
    records = []
    for row in rows:
        rank_val  = _cell(row, 0)
        state_val = _cell(row, 1)
        per100k   = _cell(row, 2)
        count_val = _cell(row, 3)

        if not _is_state(state_val):
            continue

        try:
            rank_int = int(float(rank_val))
        except (ValueError, TypeError):
            rank_int = ""

        records.append({
            "Rank":                          rank_int,
            "State":                         state_val,
            "# of Reports per 100K Population": per100k.strip(),
            "# of Reports":                  _clean_count(count_val),
            "year":                          year,
            "source_file":                   f"ftc_excel_{year}",
        })

    return records


# ---------------------------------------------------------------------------
# Process one year
# ---------------------------------------------------------------------------

def process_year(year: int, wb: Workbook) -> tuple[list[dict], list[dict]]:
    """
    Returns (type_rows, ranking_rows) for one year.
    """
    cfg = YEAR_CONFIG[year]
    ranking_candidates, idt_type_sheet = cfg

    # --- IDT type data ---
    type_rows = []
    if wb.has_sheet(idt_type_sheet):
        rows = wb.rows(idt_type_sheet)
        if year == 2016:
            type_rows = parse_idt_2016_sheet(rows, year)
        else:
            type_rows = parse_idt_combined_sheet(rows, year)
        print(f"  IDT types: {len(type_rows):4d} rows  (sheet: {idt_type_sheet})")
    else:
        print(f"  [warn] IDT type sheet '{idt_type_sheet}' not found", file=sys.stderr)

    # --- Rankings ---
    ranking_rows = []
    rank_sheet_used = None
    for candidate in ranking_candidates:
        if wb.has_sheet(candidate):
            rank_sheet_used = candidate
            break

    if rank_sheet_used:
        rows = wb.rows(rank_sheet_used)
        if year == 2016:
            ranking_rows = parse_rankings_2016(rows, year)
        else:
            ranking_rows = parse_rankings_combined(rows, year)
        print(f"  Rankings:  {len(ranking_rows):4d} rows  (sheet: {rank_sheet_used})")
    else:
        print(f"  [warn] No ranking sheet found among: {ranking_candidates}", file=sys.stderr)

    return type_rows, ranking_rows


# ---------------------------------------------------------------------------
# Upsert helper
# ---------------------------------------------------------------------------

def upsert_years(existing_path: Path, new_rows: list[dict], years: list[int]) -> pd.DataFrame:
    """Drop rows for the given years from existing CSV, append new rows."""
    new_df = pd.DataFrame(new_rows)
    if existing_path.exists():
        old_df = pd.read_csv(existing_path, dtype=str)
        old_df = old_df[~old_df["year"].astype(str).isin([str(y) for y in years])]
        combined = pd.concat([old_df, new_df], ignore_index=True)
    else:
        combined = new_df
    return combined


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="FTC Consumer Sentinel Excel ingester (2009–2016)")
    ap.add_argument("--dry-run", action="store_true",
                    help="Parse and print counts without saving")
    ap.add_argument("--year", type=int, default=None,
                    help="Process only this year (default: all 2009–2016)")
    args = ap.parse_args()

    years_to_process = [args.year] if args.year else sorted(YEAR_CONFIG.keys())

    all_type_rows: list[dict] = []
    all_ranking_rows: list[dict] = []

    for year in years_to_process:
        # Locate the file (try .xls then .xlsx)
        path = None
        for ext in [".xls", ".xlsx"]:
            candidate = FTC_DIR / f"csn_data_book_cy{year}{ext}"
            if candidate.exists():
                path = candidate
                break

        if path is None:
            print(f"  [skip] No file found for {year}", file=sys.stderr)
            continue

        print(f"\n{year}  ({path.name})")
        wb = Workbook(path)
        try:
            type_rows, ranking_rows = process_year(year, wb)
        finally:
            wb.close()

        all_type_rows.extend(type_rows)
        all_ranking_rows.extend(ranking_rows)

    print(f"\nTotal IDT type rows:  {len(all_type_rows):,}")
    print(f"Total ranking rows:   {len(all_ranking_rows):,}")

    if args.dry_run:
        print("\n[dry-run] Not saving.")
        # Spot check
        sample_states = ["Alabama", "California"]
        for st in sample_states:
            rows = [r for r in all_type_rows if r["State"] == st][:3]
            if rows:
                print(f"\n{st} IDT type sample:")
                for r in rows:
                    print(f"  {r}")
        return

    OUT_RAW.mkdir(parents=True, exist_ok=True)
    processed_years = years_to_process

    type_path    = OUT_RAW / "ftc_state_idt_by_type.csv"
    ranking_path = OUT_RAW / "ftc_state_rankings_idt.csv"

    type_df    = upsert_years(type_path,    all_type_rows,    processed_years)
    ranking_df = upsert_years(ranking_path, all_ranking_rows, processed_years)

    type_df.to_csv(type_path,    index=False, encoding="utf-8")
    ranking_df.to_csv(ranking_path, index=False, encoding="utf-8")

    print(f"\nSaved {len(type_df):,} rows    → {type_path}")
    print(f"Saved {len(ranking_df):,} rows → {ranking_path}")


if __name__ == "__main__":
    main()
