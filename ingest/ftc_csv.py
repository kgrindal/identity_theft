"""
ingest/ftc_csv.py — FTC Consumer Sentinel CSV ingester (2017–2024)

Reads structured CSV files from the annual data book zip archives stored in:
    downloads/FTC_Consumer_Sentinel/consumer_sentinel_data_book_{year}_data/

Outputs three source-faithful raw CSVs:
    output/raw/ftc_state_rankings_idt.csv   — state rank + IDT report counts per year
    output/raw/ftc_state_idt_by_type.csv    — state × theft type breakdown per year
    output/raw/ftc_idt_by_type_national.csv — national IDT type breakdown per year

All numeric values kept as strings; all column names match source files.
Normalization (type conversion, renames) happens in normalize.py.

Usage:
    python3 ingest/ftc_csv.py
    python3 ingest/ftc_csv.py --year 2023
    python3 ingest/ftc_csv.py --dry-run
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT     = Path(__file__).resolve().parent.parent
FTC_BASE = ROOT / "downloads" / "FTC_Consumer_Sentinel"
OUT_RAW  = ROOT / "output" / "raw"

YEARS = list(range(2017, 2025))

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def read_ftc_csv(path: Path) -> pd.DataFrame | None:
    """
    FTC CSVs have a 2-row preamble (title row + blank row) before the real header.
    Encoding is often latin-1 / cp1252, not utf-8.
    """
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            df = pd.read_csv(path, skiprows=2, encoding=enc, dtype=str)
            # Drop fully-empty rows and columns
            df = df.dropna(how="all").reset_index(drop=True)
            df = df.loc[:, ~df.columns.str.match(r"^Unnamed")]
            return df
        except UnicodeDecodeError:
            continue
        except Exception as e:
            print(f"  [warn] Could not read {path.name}: {e}", file=sys.stderr)
            return None
    print(f"  [warn] Encoding failed for {path.name}", file=sys.stderr)
    return None


def find_file(folder: Path, patterns: list[str]) -> Path | None:
    """Find the first file in folder matching any of the given substrings (case-insensitive)."""
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() == ".csv":
            name_lower = f.name.lower()
            if any(p.lower() in name_lower for p in patterns):
                return f
    return None


# ---------------------------------------------------------------------------
# Per-table parsers
# ---------------------------------------------------------------------------

def parse_state_rankings_idt(folder: Path, year: int) -> list[dict]:
    """
    State Rankings: Identity Theft Reports
    Columns: Rank, State, Reports per 100K Population, # of Reports
    """
    path = find_file(folder, ["state_rankings_identity", "state_ranking_identity"])
    if not path:
        print(f"  [warn] {year}: state IDT rankings file not found", file=sys.stderr)
        return []

    df = read_ftc_csv(path)
    if df is None or df.empty:
        return []

    rows = []
    for _, row in df.iterrows():
        r = {k: str(v).strip() for k, v in row.items()}
        r["year"] = str(year)
        r["source_file"] = path.name
        rows.append(r)
    return rows


def parse_state_idt_by_type(folder: Path, year: int) -> list[dict]:
    """
    State Identity Theft Reports by type
    Columns: State, Theft Type, # of Reports, Percentage
    """
    path = find_file(folder, ["state_identity_theft_report", "state_idt_report"])
    if not path:
        print(f"  [warn] {year}: state IDT by type file not found", file=sys.stderr)
        return []

    df = read_ftc_csv(path)
    if df is None or df.empty:
        return []

    # Forward-fill State column (state name only appears on first row per state)
    state_col = df.columns[0]
    df[state_col] = df[state_col].replace("", pd.NA).ffill()

    rows = []
    for _, row in df.iterrows():
        r = {k: str(v).strip() for k, v in row.items()}
        r["year"] = str(year)
        r["source_file"] = path.name
        rows.append(r)
    return rows


def parse_national_idt_by_type(folder: Path, year: int) -> list[dict]:
    """
    National Identity Theft Reports by Type (not state-level)
    Columns: Theft Type, Theft Subtype, # of Reports, % Difference From Previous Year
    """
    path = find_file(folder, ["identity_theft_reports_by_type"])
    if not path:
        print(f"  [warn] {year}: national IDT by type file not found", file=sys.stderr)
        return []

    df = read_ftc_csv(path)
    if df is None or df.empty:
        return []

    # Forward-fill Theft Type column
    type_col = df.columns[0]
    df[type_col] = df[type_col].replace("", pd.NA).ffill()

    rows = []
    for _, row in df.iterrows():
        r = {k: str(v).strip() for k, v in row.items()}
        r["year"] = str(year)
        r["source_file"] = path.name
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="FTC Consumer Sentinel CSV ingester (2017–2024)")
    ap.add_argument("--year", type=int, help="Process a single year only")
    ap.add_argument("--dry-run", action="store_true", help="Print counts without saving")
    args = ap.parse_args()

    years = [args.year] if args.year else YEARS

    all_rankings:  list[dict] = []
    all_by_type:   list[dict] = []
    all_national:  list[dict] = []

    for year in years:
        folder = FTC_BASE / f"consumer_sentinel_data_book_{year}_data"
        if not folder.exists():
            print(f"[skip] {year}: folder not found")
            continue
        # 2024 zip extracted into a CSVs/ subdirectory
        if (folder / "CSVs").exists():
            folder = folder / "CSVs"

        print(f"[{year}]", end="  ")

        rankings = parse_state_rankings_idt(folder, year)
        by_type  = parse_state_idt_by_type(folder, year)
        national = parse_national_idt_by_type(folder, year)

        all_rankings.extend(rankings)
        all_by_type.extend(by_type)
        all_national.extend(national)

        print(f"rankings={len(rankings)}  by_type={len(by_type)}  national={len(national)}")

    print(f"\nTotal state rankings rows:  {len(all_rankings):,}")
    print(f"Total state IDT-type rows:  {len(all_by_type):,}")
    print(f"Total national type rows:   {len(all_national):,}")

    if args.dry_run:
        print("[dry-run] Not saving.")
        # Sample output
        if all_rankings:
            print("\nSample rankings row:")
            print(all_rankings[0])
        if all_by_type:
            print("\nSample by-type row:")
            print(all_by_type[0])
        return

    OUT_RAW.mkdir(parents=True, exist_ok=True)

    for data, fname in [
        (all_rankings, "ftc_state_rankings_idt.csv"),
        (all_by_type,  "ftc_state_idt_by_type.csv"),
        (all_national, "ftc_idt_by_type_national.csv"),
    ]:
        if data:
            path = OUT_RAW / fname
            pd.DataFrame(data).to_csv(path, index=False, encoding="utf-8")
            print(f"Saved: {path}  ({len(data):,} rows)")


if __name__ == "__main__":
    main()
