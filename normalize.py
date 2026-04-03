"""
normalize.py — Identity Theft pipeline Layer 2

Reads raw CSVs from output/raw/, applies canonical schemas, and writes
cleaned CSVs to output/cleaned/.

Cleaned outputs:
    ic3_crime.csv          — IC3 state/year/crime_type with canonical labels + descriptor flag
    ic3_age.csv            — IC3 state/year/age_range with parsed counts and losses
    ftc_state_idt.csv      — FTC state/year summary (rank, per-100K, total reports)
    ftc_state_idt_type.csv — FTC state/year/theft_type with canonical labels

Canonical type mappings are in config/ic3_mappings.py and config/ftc_mappings.py.
Edit those files to adjust consolidations — no changes needed here.

Usage:
    python3 normalize.py
    python3 normalize.py --source ic3_crime     # single table
    python3 normalize.py --dry-run              # print row counts, don't save
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT     = Path(__file__).resolve().parent
RAW_DIR  = ROOT / "output" / "raw"
NORM_DIR = ROOT / "output" / "cleaned"

# Import canonical mappings from config/
sys.path.insert(0, str(ROOT))
from config.ic3_mappings import IC3_CRIME_TYPE_MAP, IC3_DESCRIPTORS
from config.ftc_mappings  import FTC_THEFT_TYPE_MAP

# State name → 2-letter abbreviation (shared with ic3_html.py)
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
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_count(value) -> int | None:
    """'1,234' → 1234. Returns None for blank/non-numeric."""
    if pd.isna(value):
        return None
    s = re.sub(r"[,\s]", "", str(value).strip())
    try:
        return int(s)
    except ValueError:
        return None


def parse_usd(value) -> float | None:
    """'$1,234,567' → 1234567.0. Returns None for blank/non-numeric."""
    if pd.isna(value):
        return None
    s = re.sub(r"[\$,\s]", "", str(value).strip())
    try:
        return float(s)
    except ValueError:
        return None


def parse_pct(value) -> float | None:
    """'44%' → 0.44, '0.44' → 0.44. Returns None for blank."""
    if pd.isna(value):
        return None
    s = str(value).strip().replace("%", "")
    try:
        f = float(s)
        return f / 100.0 if f > 1 else f
    except ValueError:
        return None


def add_state_abbr(df: pd.DataFrame, state_col: str = "state") -> pd.DataFrame:
    """Add state_abbr column derived from full state name, if not already present."""
    if "state_abbr" not in df.columns:
        df = df.copy()
        df["state_abbr"] = df[state_col].map(STATE_ABBR)
    return df


def save(df: pd.DataFrame, filename: str, dry_run: bool) -> None:
    if dry_run:
        print(f"  [dry-run] {filename}: {len(df):,} rows")
        return
    NORM_DIR.mkdir(parents=True, exist_ok=True)
    path = NORM_DIR / filename
    df.to_csv(path, index=False, encoding="utf-8")
    print(f"  Saved {len(df):,} rows → {path}")


# ---------------------------------------------------------------------------
# IC3 crime types
# ---------------------------------------------------------------------------

def normalize_ic3_crime(dry_run: bool = False) -> pd.DataFrame:
    print("\n[ic3_crime]")
    df = pd.read_csv(RAW_DIR / "ic3_crime_types.csv", dtype=str)

    # Rename raw crime type column, keep original for audit
    df = df.rename(columns={"Crime Type": "crime_type_raw"})

    # Apply canonical consolidation map
    df["crime_type"] = df["crime_type_raw"].map(IC3_CRIME_TYPE_MAP).fillna(df["crime_type_raw"])

    # Tag descriptors
    df["is_descriptor"] = df["crime_type"].isin(IC3_DESCRIPTORS)

    # Parse numeric columns
    df["victim_count"]      = df["Victim Count"].apply(parse_count)
    df["victim_loss_usd"]   = df["Victim Loss Amount"].apply(parse_usd)
    df["subject_count"]     = df["Subject Count"].apply(parse_count)
    df["subject_loss_usd"]  = df["Subject Loss Amount"].apply(parse_usd)

    # Drop raw string columns (now parsed)
    df = df.drop(columns=["Victim Count", "Victim Loss Amount",
                           "Subject Count", "Subject Loss Amount"])

    # Cast year to int
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")

    # Add source tag
    df["source"] = "IC3"

    # Final column order
    df = df[["state", "state_abbr", "year", "crime_type_raw", "crime_type",
             "is_descriptor", "victim_count", "victim_loss_usd",
             "subject_count", "subject_loss_usd", "source"]]

    print(f"  Rows: {len(df):,}")
    print(f"  Descriptors: {df['is_descriptor'].sum():,}")
    print(f"  Canonical crime types: {df['crime_type'].nunique()}")
    print(f"  Consolidated {(df['crime_type'] != df['crime_type_raw']).sum():,} raw labels → canonical")

    save(df, "ic3_crime.csv", dry_run)
    return df


# ---------------------------------------------------------------------------
# IC3 age
# ---------------------------------------------------------------------------

def normalize_ic3_age(dry_run: bool = False) -> pd.DataFrame:
    print("\n[ic3_age]")
    df = pd.read_csv(RAW_DIR / "ic3_age.csv", dtype=str)

    df["victim_count"]    = df["Count"].apply(parse_count)
    df["victim_loss_usd"] = df["Amount Loss"].apply(parse_usd)

    df = df.drop(columns=["Count", "Amount Loss"])
    df = df.rename(columns={"Age Range": "age_range"})
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["source"] = "IC3"

    df = df[["state", "state_abbr", "year", "age_range",
             "victim_count", "victim_loss_usd", "source"]]

    print(f"  Rows: {len(df):,}")
    save(df, "ic3_age.csv", dry_run)
    return df


# ---------------------------------------------------------------------------
# FTC state IDT summary
# ---------------------------------------------------------------------------

def normalize_ftc_state_idt(dry_run: bool = False) -> pd.DataFrame:
    print("\n[ftc_state_idt]")
    df = pd.read_csv(RAW_DIR / "ftc_state_rankings_idt.csv", dtype=str)

    # Coalesce the two "reports per 100K" column variants across years
    # 2017: "# of Reports per 100K Population"
    # 2018+: "Reports per 100K Population"
    per_100k_cols = [c for c in df.columns if "100k" in c.lower() or "100,000" in c.lower()
                     or "100k" in c.lower() or "per 100" in c.lower()]
    if len(per_100k_cols) >= 2:
        df["reports_per_100k_raw"] = df[per_100k_cols[0]].fillna(df[per_100k_cols[1]])
    elif per_100k_cols:
        df["reports_per_100k_raw"] = df[per_100k_cols[0]]
    else:
        df["reports_per_100k_raw"] = None

    # Report count column
    report_count_col = next((c for c in df.columns if "# of reports" in c.lower()
                             and "100" not in c.lower()), None)

    df["idt_rank"]         = df["Rank"].apply(parse_count).astype("Int64")
    df["reports_per_100k"] = df["reports_per_100k_raw"].apply(parse_usd).round(1)
    df["report_count"]     = (df[report_count_col].apply(parse_count).astype("Int64")
                               if report_count_col else None)

    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")

    # Add state_abbr from full name
    df = add_state_abbr(df, state_col="State")
    df = df.rename(columns={"State": "state"})

    df["source"] = "FTC"

    df = df[["state", "state_abbr", "year", "idt_rank",
             "reports_per_100k", "report_count", "source"]]

    # Drop non-state rows (footnotes, totals, blank rows)
    df = df[df["state"].notna() & df["state"].str.strip().ne("")
            & df["idt_rank"].notna()]

    print(f"  Rows: {len(df):,}")
    print(f"  Years: {sorted(df['year'].dropna().unique().tolist())}")
    save(df, "ftc_state_idt.csv", dry_run)
    return df


# ---------------------------------------------------------------------------
# FTC state IDT by type
# ---------------------------------------------------------------------------

def normalize_ftc_state_idt_type(dry_run: bool = False) -> pd.DataFrame:
    print("\n[ftc_state_idt_type]")
    df = pd.read_csv(RAW_DIR / "ftc_state_idt_by_type.csv", dtype=str)

    # Coalesce the two theft type column variants across years
    # 2017: "Identity Theft Type"
    # 2018+: "Theft Type"
    type_cols = [c for c in df.columns if "theft type" in c.lower()]
    if len(type_cols) >= 2:
        df["theft_type_raw"] = df[type_cols[0]].fillna(df[type_cols[1]])
    elif type_cols:
        df["theft_type_raw"] = df[type_cols[0]]
    else:
        print("  [warn] Could not find theft type column", file=sys.stderr)
        df["theft_type_raw"] = None

    # Apply canonical map
    df["theft_type"] = df["theft_type_raw"].map(FTC_THEFT_TYPE_MAP).fillna(df["theft_type_raw"])

    # Report count and percentage
    report_col = next((c for c in df.columns if "# of reports" in c.lower()), None)
    pct_col    = next((c for c in df.columns if "percentage" in c.lower()), None)

    df["report_count"]       = df[report_col].apply(parse_count) if report_col else None
    df["pct_of_state_total"] = df[pct_col].apply(parse_pct) if pct_col else None

    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")

    # Add state_abbr from full name
    df = add_state_abbr(df, state_col="State")
    df = df.rename(columns={"State": "state"})

    df["source"] = "FTC"

    df = df[["state", "state_abbr", "year", "theft_type_raw", "theft_type",
             "report_count", "pct_of_state_total", "source"]]

    # Drop rows without a valid state or theft type
    df = df[df["state"].notna() & df["state"].str.strip().ne("")
            & df["theft_type_raw"].notna()]

    print(f"  Rows: {len(df):,}")
    print(f"  Canonical theft types: {df['theft_type'].nunique()}")
    print(f"  Consolidated {(df['theft_type'] != df['theft_type_raw']).sum():,} raw labels → canonical")
    save(df, "ftc_state_idt_type.csv", dry_run)
    return df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

SOURCES = {
    "ic3_crime":          normalize_ic3_crime,
    "ic3_age":            normalize_ic3_age,
    "ftc_state_idt":      normalize_ftc_state_idt,
    "ftc_state_idt_type": normalize_ftc_state_idt_type,
}

def main() -> None:
    ap = argparse.ArgumentParser(description="Identity theft pipeline normalizer")
    ap.add_argument("--source", choices=list(SOURCES.keys()),
                    help="Normalize a single source only")
    ap.add_argument("--dry-run", action="store_true",
                    help="Print counts without saving files")
    args = ap.parse_args()

    targets = [args.source] if args.source else list(SOURCES.keys())

    for name in targets:
        SOURCES[name](dry_run=args.dry_run)

    print("\nDone.")


if __name__ == "__main__":
    main()
