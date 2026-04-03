# Project: Identity Theft Reports

## Location
`/workspace/group/identity_theft/`

## What this project is
A Python ETL pipeline ingesting identity theft and internet crime complaint data from two federal sources, normalized into a research-ready dataset. Independent pipeline from the breach notifications project, but designed for future state/year joins with `breaches_project/output/combined/combined.csv`.

## Architecture
Same three-layer pattern as the breach project:
```
Layer 1 — Raw:      ingest/           →  output/raw/*.csv       (source-faithful column names)
Layer 2 — Cleaned:  normalize.py      →  output/cleaned/*.csv   (canonical schema)
Layer 3 — Combined: combine.py        →  output/combined/       (final research files + coverage spine)
```

## Data Sources

### IC3 — FBI Internet Crime Complaint Center
- **Source**: https://www.ic3.gov/annualreport/reports
- **Format**: HTML state reports (2016–2024), PDF national reports (2005–2016)
- **Coverage**: 57 states/territories per year
- **Update cadence**: Annual (spring)
- **Local files**: `downloads/IC3_HTML_Reports/{year}/` — 57 HTML files per year

| Years | Format | Location | Status |
|-------|--------|----------|--------|
| 2016–2024 | HTML (57 states × 9 years = 513 files) | `downloads/IC3_HTML_Reports/` | Downloaded ✅ |
| 2005–2016 | PDF (national annual reports, missing 2014) | `downloads/IC3_PDF_Reports/` | Downloaded ✅ |

**HTML structure** (consistent across all years): 5 tables per file
- Table 0: Crime Type × Victim Count
- Table 1: Crime Type × Loss Amount
- Table 2: Crime Type × Subject Count
- Table 3: Crime Type × Subject Loss Amount
- Table 4: Age Range × Count + Loss Amount

Row count varies by year (23 crime types 2016–2019; 19 crime types 2023+) — some categories consolidated over time.

### FTC Consumer Sentinel Network
- **Source**: https://www.ftc.gov/enforcement/consumer-sentinel-network/reports
- **Format**: Excel workbooks (2009–2016), CSV zip archives (2017–2024)
- **Update cadence**: Annual (spring)
- **Local files**: `downloads/FTC_Consumer_Sentinel/`

| Years | Format | Location | Status |
|-------|--------|----------|--------|
| 2009–2016 | Excel (.xls/.xlsx) — page-per-sheet workbooks | `downloads/FTC_Consumer_Sentinel/csn_data_book_cy{year}.*` | Downloaded ✅ |
| 2017–2024 | CSV zip — national CSVs + per-state MSA files | `downloads/FTC_Consumer_Sentinel/consumer_sentinel_data_book_{year}_data/` | Downloaded ✅ |

**Format break at 2017**: Pre-2017 is Excel workbooks organized by report page (inconsistent sheet names). Post-2017 is structured CSV files. Ingest scripts need two separate approaches.

**CSV structure (2017–2024)**: Each year folder contains:
- ~26 national-level CSVs (complaint categories, payment methods, contact methods, age ranges, state rankings, etc.)
- `State MSA Fraud and Other data/` — 51 state/territory CSVs
- `State MSA Identity Theft data/` — 51 state/territory CSVs (separate from 2019 onward)

## Prior Scripts
`archive/2025_project/` contains prior scripts in varying states of completion:
- `IC3_Scrape_Count.py`, `IC3_Scrape_Age.py` — partial HTML scrapers, not fully generalized
- `pdf_scrape_carefully.py`, `pdf_scrape_tables.py` — PDF extraction using `tabula` (hardcoded paths)
- `ic3_analysis.py`, `ic3_read.py` — downstream analysis reading from already-processed CSVs

## Taxonomy Note: IC3 and FTC Are Not Directly Comparable
IC3 classifies all internet crime complaints (~44 canonical types); identity theft is just one of them.
FTC classifies only identity theft reports into 7 subtypes:
- Bank Fraud, Credit Card Fraud, Employment or Tax-Related Fraud
- Government Documents or Benefits Fraud, Loan or Lease Fraud
- Phone or Utilities Fraud, Other Identity Theft

These taxonomies do **not** map cleanly to each other. The files are kept separate and joined only by `state_abbr + year`. The most defensible cross-source comparison is IC3's `Identity Theft` crime type total vs. FTC's total `report_count` per state/year.

## Current Pipeline Status

### Ingest (Layer 1) ✅ Complete
| Script | Output | Rows | Years |
|--------|--------|------|-------|
| `ingest/ic3_html.py` | `output/raw/ic3_crime_types.csv` | 17,556 | 2016–2024 |
| `ingest/ic3_html.py` | `output/raw/ic3_age.csv` | 3,078 | 2016–2024 |
| `ingest/ftc_csv.py` | `output/raw/ftc_state_rankings_idt.csv` | 432 | 2017–2024 |
| `ingest/ftc_csv.py` | `output/raw/ftc_state_idt_by_type.csv` | 2,876 | 2017–2024 |
| `ingest/ftc_csv.py` | `output/raw/ftc_idt_by_type_national.csv` | 255 | 2017–2024 |

Pending:
- `ingest/ftc_excel.py` — FTC 2009–2016 Excel workbooks (not yet written)
- IC3 PDFs 2005–2016 — assess complexity before committing

### Normalize (Layer 2) ✅ Complete
| Output file | Rows | Notes |
|-------------|------|-------|
| `output/cleaned/ic3_crime.csv` | 17,556 | 44 canonical types; 1,026 descriptor rows flagged |
| `output/cleaned/ic3_age.csv` | 3,078 | Age × count/loss by state/year |
| `output/cleaned/ftc_state_idt.csv` | 400 | 2017–2024, state rank + per-100K + report count |
| `output/cleaned/ftc_state_idt_type.csv` | 2,860 | 7 canonical theft types; 624 raw labels consolidated |

Canonical type mappings are editable in:
- `config/ic3_mappings.py` — IC3_CRIME_TYPE_MAP, IC3_DESCRIPTORS
- `config/ftc_mappings.py` — FTC_THEFT_TYPE_MAP

### Combine (Layer 3) ⏳ Pending
`combine.py` not yet written. Plan:
- Pass through the 4 cleaned tables to `output/combined/`
- Produce `state_year_coverage.csv` — spine showing which state × year combinations have IC3 and/or FTC data

## Running the Pipeline
```bash
cd /workspace/group/identity_theft
python3 ingest/ic3_html.py       # re-parse HTML downloads → raw CSVs
python3 ingest/ftc_csv.py        # re-parse FTC CSV archives → raw CSVs
python3 normalize.py             # clean + canonicalize → cleaned CSVs
python3 combine.py               # finalize → combined/
```

Single table re-run:
```bash
python3 normalize.py --source ic3_crime
python3 normalize.py --dry-run
```

## Linkage with Breach Project
- Join key: `state_abbr` (two-letter code) + `year`
- Both projects use the same STATE_ABBR mapping
- Cross-project analysis should live in a separate top-level `analysis/` folder

## Next Steps (in priority order)
1. Write `combine.py` — coverage spine + pass-through to `output/combined/`
2. Write `ingest/ftc_excel.py` — FTC 2009–2016 Excel workbooks (extends FTC back to 2009)
3. Assess IC3 PDFs 2005–2016 — national-level only, no state breakdown
4. Schedule annual refresh cron (IC3 and FTC publish in spring)

## Key References
- IC3 Annual Reports: https://www.ic3.gov/AnnualReport/Reports
- FTC Consumer Sentinel: https://www.ftc.gov/enforcement/consumer-sentinel-network/reports
- Prior code: `archive/2025_project/`
- User GitHub: https://github.com/kgrindal/ic3
