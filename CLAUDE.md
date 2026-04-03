# Project: Identity Theft Reports

## Location
`/workspace/group/identity_theft/`

## What this project is
A Python ETL pipeline ingesting identity theft and internet crime complaint data from two federal sources, normalized into a research-ready datasets. Independent pipeline from the breach notifications project, but designed for future state/year joins.

## Architecture
Same three-layer pattern as the breach project:
```
Layer 1 — Raw:      ingest/           →  output/raw/*.csv       (source-faithful column names)
Layer 2 — Cleaned:  normalize.py      →  output/cleaned/*.csv   (canonical schema)
Layer 3 — Combined: (skipped)         →  cleaned files ARE the final outputs
```
source ven
## Data Sources

### IC3 — FBI Internet Crime Complaint Center
- **Source**: https://www.ic3.gov/annualreport/reports
- **Format**: HTML state reports (2016–2024), PDF national reports (2005–2016)
- **Coverage**: 57 states/territories per year (HTML); 51 states for 2015 PDF
- **Update cadence**: Annual (spring)
- **Local files**: `downloads/IC3_HTML_Reports/{year}/` — 57 HTML files per year

| Years | Format | Location | Status |
|-------|--------|----------|--------|
| 2015 | PDF (2015_IC3Report.pdf) | `downloads/IC3_PDF_Reports/` | Ingested ✅ |
| 2016–2024 | HTML (57 states × 9 years = 513 files) | `downloads/IC3_HTML_Reports/` | Ingested ✅ |
| 2005–2014 | PDF (national annual reports, missing 2014) | `downloads/IC3_PDF_Reports/` | Downloaded, not yet ingested |

**HTML structure** (consistent across all years): 5 tables per file
- Table 0: Crime Type × Victim Count
- Table 1: Crime Type × Loss Amount
- Table 2: Crime Type × Subject Count
- Table 3: Crime Type × Subject Loss Amount
- Table 4: Age Range × Count + Loss Amount

**2015 PDF structure**: 4 pages per state (51 states + DC)
- Page +0: Victim Demographics (age/gender) + Crime Type by Victim Count
- Page +1: Crime Type by Loss (Victim Location)
- Page +2: Crime Type by Subject Count
- Page +3: Crime Type by Loss (Subject Location)

Row count varies by year (23 crime types 2016–2019; 19 crime types 2023+) — some categories consolidated over time.

### FTC Consumer Sentinel Network
- **Source**: https://www.ftc.gov/enforcement/consumer-sentinel-network/reports
- **Format**: Excel workbooks (2009–2016), CSV zip archives (2017–2024)
- **Update cadence**: Annual (spring)
- **Local files**: `downloads/FTC_Consumer_Sentinel/`

| Years | Format | Location | Status |
|-------|--------|----------|--------|
| 2009–2016 | Excel (.xls/.xlsx) — page-per-sheet workbooks | `downloads/FTC_Consumer_Sentinel/csn_data_book_cy{year}.*` | Ingested ✅ |
| 2017–2024 | CSV zip — national CSVs + per-state MSA files | `downloads/FTC_Consumer_Sentinel/consumer_sentinel_data_book_{year}_data/` | Ingested ✅ |

**Format break at 2017**: Pre-2017 is Excel workbooks organized by report page (inconsistent sheet names). Post-2017 is structured CSV files.

**Key sheets in Excel workbooks (2009–2016)**:
- IDT by type: `Pg 17-68` (2009–2010), `pg 22-73` (2011), `pg 21-72` (2012–2014), `pg 22-72` (2015), `pg State_IDT` (2016)
- State rankings: `Pg 14` (2009–2010), `pg 15` (2011–2015), `page 15 IDT_JBL` (2016)

**FTC theft type label evolution** (handled by normalize.py via `config/ftc_mappings.py`):
- 2009–2010: `Employment-Related Fraud`, `Loan Fraud`, `Bank Fraud2`
- 2011–2015: `Employment-Related Fraud`, `Loan Fraud`, `Bank Fraud`
- 2016: `Employment- or Tax-Related Fraud`, `Loan or Lease Fraud`
- 2017+: `Employment or Tax-Related Fraud`, `Loan or Lease Fraud`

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
| `ingest/ic3_pdf.py` | appended to `ic3_crime_types.csv` | +1,656 | 2015 (51 states) |
| `ingest/ic3_pdf.py` | appended to `ic3_age.csv` | +306 | 2015 (51 states) |
| `ingest/ftc_csv.py` | `output/raw/ftc_state_rankings_idt.csv` | 432 | 2017–2024 |
| `ingest/ftc_csv.py` | `output/raw/ftc_state_idt_by_type.csv` | 2,876 | 2017–2024 |
| `ingest/ftc_csv.py` | `output/raw/ftc_idt_by_type_national.csv` | 255 | 2017–2024 |
| `ingest/ftc_excel.py` | appended to `ftc_state_rankings_idt.csv` | +407 | 2009–2016 |
| `ingest/ftc_excel.py` | appended to `ftc_state_idt_by_type.csv` | +3,264 | 2009–2016 |

**Raw CSV totals (after all ingest):**
- `ic3_crime_types.csv`: 19,212 rows (2015–2024)
- `ic3_age.csv`: 3,384 rows (2015–2024)
- `ftc_state_rankings_idt.csv`: 839 rows (2009–2024)
- `ftc_state_idt_by_type.csv`: 6,140 rows (2009–2024)

IC3 PDFs 2005–2014: Downloaded but not yet ingested. The 2015 ingester (`ic3_pdf.py`) can be extended to handle earlier years — structure is consistent but label names change.

### Normalize (Layer 2) ⚠️ Needs re-run
Last run incorporated 2016–2024 data. Must re-run after new ingest:
```bash
python3 normalize.py
```

| Output file | Last run rows | Notes |
|-------------|---------------|-------|
| `output/cleaned/ic3_crime.csv` | 17,556 | Needs re-run for 2015 PDF data |
| `output/cleaned/ic3_age.csv` | 3,078 | Needs re-run for 2015 PDF data |
| `output/cleaned/ftc_state_idt.csv` | 400 | Needs re-run for 2009–2016 Excel data |
| `output/cleaned/ftc_state_idt_type.csv` | 2,860 | Needs re-run + FTC_THEFT_TYPE_MAP updates |

Canonical type mappings are editable in:
- `config/ic3_mappings.py` — IC3_CRIME_TYPE_MAP, IC3_DESCRIPTORS
- `config/ftc_mappings.py` — FTC_THEFT_TYPE_MAP (needs entries for pre-2017 label variants)

## Running the Pipeline
```bash
cd /workspace/group/identity_theft

# Full re-ingest (only needed if re-downloading source files)
python3 ingest/ic3_html.py       # HTML 2016–2024
python3 ingest/ic3_pdf.py        # PDF 2015
python3 ingest/ftc_csv.py        # CSV 2017–2024
python3 ingest/ftc_excel.py      # Excel 2009–2016

# Normalize (run after any ingest change)
python3 normalize.py
python3 normalize.py --dry-run   # check without saving
python3 normalize.py --source ic3_crime  # single table
```

## Linkage with Breach Project
- Join key: `state_abbr` (two-letter code) + `year`
- Both projects use the same STATE_ABBR mapping
- Cross-project analysis should live in a separate top-level `analysis/` folder

## Next Steps (in priority order)
1. Update `config/ftc_mappings.py` — add pre-2017 label variants (`Employment-Related Fraud`, `Loan Fraud`, `Bank Fraud2`, `Employment- or Tax-Related Fraud`) then re-run `normalize.py`
2. Extend `ingest/ic3_pdf.py` to handle 2005–2014 PDFs (structure same as 2015; earlier years may have fewer crime types)
3. Schedule annual refresh cron (IC3 and FTC publish in spring)

## Key References
- IC3 Annual Reports: https://www.ic3.gov/AnnualReport/Reports
- FTC Consumer Sentinel: https://www.ftc.gov/enforcement/consumer-sentinel-network/reports
- Prior code: `archive/2025_project/`
- User GitHub: https://github.com/kgrindal/ic3
