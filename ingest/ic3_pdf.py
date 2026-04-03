"""
ingest/ic3_pdf.py — IC3 2015 PDF state report ingester

Parses 2015_IC3Report.pdf (236 pages), which contains state-level crime type
and age data in the same schema as the 2016–2024 HTML reports.

Each state spans exactly 4 consecutive pages:
  +0  Victim Demographics (age/gender) + Crime Type by Victim Count
  +1  Crime Type by Loss (Victim Location)
  +2  Crime Type by Subject Count
  +3  Crime Type by Loss (Subject Location)

Each crime type appears as a pdfplumber 3-row mini-table:
    row 0: ['', None, '', None]          ← blank
    row 1: ['', crime_type, value, '']   ← DATA
    row 2: ['', None, '', None]          ← blank

Age data is parsed from page text rather than tables, because pdfplumber's
table detector skips every other age group (alternating blank-row layout).

A "Descriptors*" separator table (1–2 rows) marks the boundary between
primary crime types and descriptor categories (e.g. Virtual Currency).

Outputs: 2015 rows appended to (replacing any prior 2015 rows in):
    output/raw/ic3_crime_types.csv
    output/raw/ic3_age.csv

Usage:
    python3 ingest/ic3_pdf.py
    python3 ingest/ic3_pdf.py --dry-run
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
import pdfplumber

ROOT    = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "downloads" / "IC3_PDF_Reports"
OUT_RAW = ROOT / "output" / "raw"

YEAR     = 2015
PDF_PATH = PDF_DIR / f"{YEAR}_IC3Report.pdf"

# ---------------------------------------------------------------------------
# State name → 2-letter abbreviation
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
# Age line regex
# Matches: "Under 20 67 $ 32,246 65 $ 18,419 132 $ 50,665"
#      or: "20 - 29 254 $ 221,802 359 $ 341,278 613 $ 563,080"
#      or: "20 – 29 ..."  (em dash variant)
#      or: "Over 60 387 $ 3,107,362 ..."
#      or: "Above 60 ..."
# Groups: (age_range, m_ct, m_loss, f_ct, f_loss, total_ct, total_loss)
# ---------------------------------------------------------------------------

AGE_LINE_RE = re.compile(
    r"(Under 20|\d{2}\s*[-\u2013]\s*\d{2}|(?:Over|Above)\s+60)"
    r"\s+([\d,]+)\s+\$\s*([\d,]+|-)"    # male count, male loss (may be "$-")
    r"\s+([\d,]+)\s+\$\s*([\d,]+|-)"    # female count, female loss
    r"\s+([\d,]+)\s+\$\s*([\d,]+|-)",   # total count, total loss
)

# Normalise age range labels to match HTML ingester output
def normalise_age_range(raw: str) -> str:
    raw = raw.strip()
    # Collapse en/em dash + surrounding spaces to " - "
    raw = re.sub(r"\s*[\u2013\u2014-]\s*", " - ", raw)
    # Standardise "Above 60" → "Over 60"
    raw = re.sub(r"(?i)above\s+60", "Over 60", raw)
    return raw


# ---------------------------------------------------------------------------
# Table parsing helpers
# ---------------------------------------------------------------------------

def _flat(table) -> str:
    """Flatten all cell text in a table to a single string for keyword detection."""
    return " ".join(str(c).strip() for row in table for c in row if c and str(c).strip())


def extract_crime_values(tables) -> tuple[dict, dict]:
    """
    Iterate pdfplumber mini-tables, return ({crime_type: value}, {descriptor: value}).

    Expects tables starting AFTER the section-header table (which is already
    consumed by the caller).  A "Descriptors*" table flips is_descriptor=True.
    """
    crimes: dict[str, str] = {}
    descriptors: dict[str, str] = {}
    is_descriptor = False

    for table in tables:
        if not table:
            continue

        flat = _flat(table)

        # Descriptor boundary
        if "Descriptors" in flat:
            is_descriptor = True
            continue

        # Each crime-type mini-table has its data in the middle (non-empty) row.
        # Structure: [blank row, ['', crime_type, value, ''], blank row]
        data_row = None
        for row in table:
            non_empty = [c.strip() for c in row if c and str(c).strip()]
            if len(non_empty) >= 2:
                data_row = non_empty
                break

        if not data_row or len(data_row) < 2:
            continue

        crime_type = data_row[0]
        value      = data_row[1]

        # Skip residual header text that leaks in
        if crime_type in ("Crime Type", "Age Range"):
            continue

        # Normalise $ format: "$ 2,152,823" → "$2,152,823"; "$ -" → "$0"
        if value.startswith("$ -") or value == "$ –":
            value = "$0"
        elif value.startswith("$ "):
            value = "$" + value[2:]

        target = descriptors if is_descriptor else crimes
        if crime_type not in target:          # keep first occurrence
            target[crime_type] = value

    return crimes, descriptors


# ---------------------------------------------------------------------------
# Age extraction (from text, not tables)
# ---------------------------------------------------------------------------

def extract_age_rows(text: str) -> list[dict]:
    """
    Parse age/gender lines from raw page text.
    Returns list of {'Age Range': ..., 'Count': ..., 'Amount Loss': ...}
    using Total Count / Total Loss columns (last pair on each matched line).
    """
    rows = []
    for m in AGE_LINE_RE.finditer(text):
        age_range   = normalise_age_range(m.group(1))
        total_count = m.group(6).replace(",", "")
        raw_loss    = m.group(7).replace(",", "")
        total_loss  = "$0" if raw_loss in ("-", "") else "$" + raw_loss
        # Match HTML ingester format: "Count" is a plain integer string;
        # "Amount Loss" carries the $ prefix without comma separators.
        # (normalize.py handles parsing later)
        rows.append({
            "Age Range":   age_range,
            "Count":       total_count,
            "Amount Loss": total_loss,
        })
    return rows


# ---------------------------------------------------------------------------
# State name extraction
# ---------------------------------------------------------------------------

def get_state_name(text: str) -> str | None:
    """
    The state name appears just before 'Victim Demographics' in page text.
    Skip page-number lines and IC3 boilerplate.
    """
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for i, line in enumerate(lines):
        if line == "Victim Demographics" and i > 0:
            candidate = lines[i - 1]
            if (candidate and
                    "Internet Crime" not in candidate and
                    not candidate.replace(" ", "").isdigit()):
                return candidate
    return None


# ---------------------------------------------------------------------------
# Per-state processing
# ---------------------------------------------------------------------------

def process_state(pages, state_name: str) -> tuple[list[dict], list[dict]]:
    """
    pages: list of 4 pdfplumber Page objects [age+vc, vl, sc, sl]
    Returns (crime_rows, age_rows) ready to concatenate into the raw CSVs.
    """
    page_vc, page_vl, page_sc, page_sl = pages

    # --- Age data (from page text on page +0) ---
    age_rows = extract_age_rows(page_vc.extract_text() or "")

    # --- Victim Count (page +0: find header table, then process remainder) ---
    tables_p0 = page_vc.extract_tables()
    vc_start = None
    for i, t in enumerate(tables_p0):
        if t and "Crime Type by Victim Count" in _flat(t):
            vc_start = i + 1
            break
    if vc_start is not None:
        vc_crimes, vc_descs = extract_crime_values(tables_p0[vc_start:])
    else:
        print(f"  [warn] {state_name}: victim count header not found", file=sys.stderr)
        vc_crimes, vc_descs = {}, {}

    # --- Victim Loss (page +1: skip Table 0 header) ---
    vl_crimes, vl_descs = extract_crime_values(page_vl.extract_tables()[1:])

    # --- Subject Count (page +2: skip Table 0 header) ---
    sc_crimes, sc_descs = extract_crime_values(page_sc.extract_tables()[1:])

    # --- Subject Loss (page +3: skip Table 0 header) ---
    sl_crimes, sl_descs = extract_crime_values(page_sl.extract_tables()[1:])

    # --- Merge crime types across all 4 metrics ---
    all_primary    = set(vc_crimes) | set(vl_crimes) | set(sc_crimes) | set(sl_crimes)
    all_descriptor = set(vc_descs)  | set(vl_descs)  | set(sc_descs)  | set(sl_descs)

    crime_rows = []
    for ct in sorted(all_primary | all_descriptor):
        is_desc = ct in all_descriptor
        if is_desc:
            vc = vc_descs.get(ct, "")
            vl = vl_descs.get(ct, "")
            sc = sc_descs.get(ct, "")
            sl = sl_descs.get(ct, "")
        else:
            vc = vc_crimes.get(ct, "")
            vl = vl_crimes.get(ct, "")
            sc = sc_crimes.get(ct, "")
            sl = sl_crimes.get(ct, "")

        crime_rows.append({
            "state":               state_name,
            "state_abbr":          STATE_ABBR.get(state_name, ""),
            "year":                YEAR,
            "Crime Type":          ct,
            "Victim Count":        vc,
            "Victim Loss Amount":  vl,
            "Subject Count":       sc,
            "Subject Loss Amount": sl,
        })

    # Attach state metadata to age rows
    for r in age_rows:
        r["state"]      = state_name
        r["state_abbr"] = STATE_ABBR.get(state_name, "")
        r["year"]       = YEAR

    return crime_rows, age_rows


# ---------------------------------------------------------------------------
# Find state page boundaries
# ---------------------------------------------------------------------------

def find_state_pages(pdf) -> list[tuple[str, int]]:
    """
    Scan all pages for 'Victim Demographics' (not 'continued') to locate
    each state's first page (0-indexed).  Returns [(state_name, page_idx), ...].
    """
    boundaries = []
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        if "Victim Demographics" in text and "continued" not in text:
            state = get_state_name(text)
            if state:
                boundaries.append((state, i))
    return boundaries


# ---------------------------------------------------------------------------
# Save / upsert
# ---------------------------------------------------------------------------

def upsert_year(existing_path: Path, new_rows: list[dict], year: int) -> pd.DataFrame:
    """
    Load existing CSV (if present), drop any rows for `year`, append new rows.
    Returns the combined DataFrame.
    """
    new_df = pd.DataFrame(new_rows)
    if existing_path.exists():
        old_df = pd.read_csv(existing_path, dtype=str)
        old_df = old_df[old_df["year"].astype(str) != str(year)]
        combined = pd.concat([old_df, new_df], ignore_index=True)
    else:
        combined = new_df
    return combined


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=f"IC3 {YEAR} PDF state report ingester")
    ap.add_argument("--dry-run", action="store_true",
                    help="Parse and print counts without saving")
    args = ap.parse_args()

    if not PDF_PATH.exists():
        sys.exit(f"PDF not found: {PDF_PATH}")

    all_crime_rows: list[dict] = []
    all_age_rows:   list[dict] = []

    print(f"Opening {PDF_PATH.name} …")

    with pdfplumber.open(PDF_PATH) as pdf:
        boundaries = find_state_pages(pdf)
        print(f"Found {len(boundaries)} states")

        for state_name, start_idx in boundaries:
            # Each state spans 4 pages; guard against PDF end
            if start_idx + 3 >= len(pdf.pages):
                print(f"  [warn] {state_name}: not enough pages", file=sys.stderr)
                continue

            pages = pdf.pages[start_idx : start_idx + 4]
            crime_rows, age_rows = process_state(pages, state_name)

            all_crime_rows.extend(crime_rows)
            all_age_rows.extend(age_rows)

            print(f"  {state_name:<30}  crimes={len(crime_rows):3d}  age_rows={len(age_rows)}")

    print(f"\nTotal crime rows: {len(all_crime_rows):,}")
    print(f"Total age rows:   {len(all_age_rows):,}")

    if args.dry_run:
        print("[dry-run] Not saving.")
        # Spot-check one state
        sample = [r for r in all_crime_rows if r["state"] == "Alabama"]
        if sample:
            print(f"\nAlabama sample ({len(sample)} rows):")
            for r in sample[:5]:
                print(f"  {r}")
        return

    OUT_RAW.mkdir(parents=True, exist_ok=True)

    crime_df = upsert_year(OUT_RAW / "ic3_crime_types.csv", all_crime_rows, YEAR)
    age_df   = upsert_year(OUT_RAW / "ic3_age.csv",         all_age_rows,   YEAR)

    crime_path = OUT_RAW / "ic3_crime_types.csv"
    age_path   = OUT_RAW / "ic3_age.csv"

    crime_df.to_csv(crime_path, index=False, encoding="utf-8")
    age_df.to_csv(age_path,   index=False, encoding="utf-8")

    print(f"\nSaved {len(crime_df):,} rows → {crime_path}")
    print(f"Saved {len(age_df):,} rows   → {age_path}")


if __name__ == "__main__":
    main()
