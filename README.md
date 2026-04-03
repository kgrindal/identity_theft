# Identity Theft Reports

A Python ETL pipeline that collects, cleans, and combines identity theft and internet crime complaint data from two federal sources into research-ready CSV files.

---

## Data Sources

### IC3 — FBI Internet Crime Complaint Center
Annual state-level reports from [ic3.gov/annualreport/reports](https://www.ic3.gov/annualreport/reports).

- **Coverage**: 2015–2024 (10 years), 51–58 states/territories per year
- **Metrics**: Crime type × victim count, victim loss, subject count, subject loss; age/gender demographics
- **Format**: HTML state reports (2016–2024), PDF national report (2015)

### FTC Consumer Sentinel Network
Annual state-level data books from [ftc.gov/enforcement/consumer-sentinel-network/reports](https://www.ftc.gov/enforcement/consumer-sentinel-network/reports).

- **Coverage**: 2009–2024 (16 years), ~50 states/territories per year
- **Metrics**: Identity theft type by state; state ranking by complaints per 100K population
- **Format**: CSV zip archives (2017–2024), Excel workbooks (2009–2016)

> **Note**: IC3 and FTC measure different things and use different taxonomies. IC3 counts all internet crime complaints (~44 crime types); identity theft is one of them. FTC counts only identity theft reports and classifies them into 8 subtypes. The two datasets are kept separate and joined by `state_abbr + year`.

---

## Output Files

All cleaned outputs are in `output/cleaned/`. These are the final research-ready files.

| File | Rows | Years | Description |
|------|------|-------|-------------|
| `ic3_crime.csv` | 19,212 | 2015–2024 | IC3 crime type × victim/subject counts and losses by state/year |
| `ic3_age.csv` | 3,384 | 2015–2024 | IC3 victim age range × count and loss by state/year |
| `ftc_state_idt.csv` | 800 | 2009–2024 | FTC state-level IDT totals: rank, report count, reports per 100K |
| `ftc_state_idt_type.csv` | 6,124 | 2009–2024 | FTC identity theft type × report count by state/year |

**Join key**: `state_abbr` (two-letter code) + `year` across all four files.

### IC3 Schema (`ic3_crime.csv`)

| Column | Description |
|--------|-------------|
| `state` | Full state/territory name |
| `state_abbr` | Two-letter abbreviation |
| `year` | Report year |
| `crime_type` | Canonical crime type label |
| `crime_type_raw` | Original label from source |
| `is_descriptor` | `True` for descriptor categories (e.g. Cryptocurrency) not included in state totals |
| `victim_count` | Number of victims in this state |
| `victim_loss_usd` | Total victim losses (USD) |
| `subject_count` | Number of subjects located in this state |
| `subject_loss_usd` | Total subject-location losses (USD) |

### FTC Identity Theft Type Schema (`ftc_state_idt_type.csv`)

| Column | Description |
|--------|-------------|
| `state` | Full state/territory name |
| `state_abbr` | Two-letter abbreviation |
| `year` | Report year |
| `theft_type` | Canonical theft type (8 types, see below) |
| `theft_type_raw` | Original label from source |
| `report_count` | Number of IDT reports of this type |
| `pct_of_state_total` | Share of state's total IDT reports |

**FTC canonical theft types** (labels consolidated across years):
- Bank Fraud
- Credit Card Fraud
- Employment or Tax-Related Fraud
- Government Documents or Benefits Fraud
- Loan or Lease Fraud
- Other Identity Theft
- Phone or Utilities Fraud
- Attempted Identity Theft *(pre-2017 only; not reported in 2017+ CSV files)*

---

## Pipeline Architecture

```
Layer 1 — Raw       ingest/*.py         →  output/raw/*.csv       source column names preserved
Layer 2 — Cleaned   normalize.py        →  output/cleaned/*.csv   canonical schema applied
```

The cleaned files are the final outputs. No combine step is needed — each file already spans all states and years.

### Ingest Scripts

| Script | Source | Years |
|--------|--------|-------|
| `ingest/ic3_html.py` | IC3 HTML state reports | 2016–2024 |
| `ingest/ic3_pdf.py` | IC3 PDF national report | 2015 |
| `ingest/ftc_csv.py` | FTC CSV zip archives | 2017–2024 |
| `ingest/ftc_excel.py` | FTC Excel workbooks | 2009–2016 |

### Canonical Type Mappings

Crime type label consolidation (e.g. `BEC/EAC` → `BEC`, `Malware/Scareware/Virus` → `Malware`) is handled by editable config files — edit and re-run `normalize.py` without touching any ingest scripts:

- `config/ic3_mappings.py` — IC3 crime type map + descriptor set
- `config/ftc_mappings.py` — FTC theft type map (handles label changes across 2009–2024)

---

## Running the Pipeline

```bash
cd identity_theft

# Install dependencies (first time)
pip install -r requirements.txt

# Re-run normalization after editing mappings
python3 normalize.py

# Dry-run (no files written)
python3 normalize.py --dry-run

# Single table only
python3 normalize.py --source ic3_crime

# Full re-ingest (only needed after re-downloading source files)
python3 ingest/ic3_html.py       # HTML 2016–2024
python3 ingest/ic3_pdf.py        # PDF 2015
python3 ingest/ftc_csv.py        # CSV 2017–2024
python3 ingest/ftc_excel.py      # Excel 2009–2016
```

---

## Source File Layout

```
downloads/
  IC3_HTML_Reports/
    2016/ … 2024/          57 HTML files per year
  IC3_PDF_Reports/
    2015_IC3Report.pdf      ingested
    2005–2014 PDFs          downloaded, not yet ingested
  FTC_Consumer_Sentinel/
    csn_data_book_cy2009.xls … csn_data_book_cy2016.xlsx
    consumer_sentinel_data_book_2017_data/ … _2024_data/
```

---

## Potential Future Work

- Extend `ingest/ic3_pdf.py` to cover 2005–2014 PDFs (structure matches 2015; earlier years have fewer crime types)
- Schedule annual refresh (IC3 and FTC publish updated data each spring)
- Link with `breaches_project/output/combined/combined.csv` via `state_abbr + year`
