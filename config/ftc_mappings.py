"""
config/ftc_mappings.py — FTC Consumer Sentinel theft type canonical mappings

Edit this file to:
  - Consolidate theft type labels that changed names across years
  - Add new theft types if FTC updates their categories

Used by: normalize.py
"""

# ---------------------------------------------------------------------------
# FTC theft type consolidation
#
# Maps raw source labels → canonical label.
# Any raw label NOT in this dict is kept as-is.
#
# Note: FTC used abbreviated labels (e.g. "Credit Card") in some years
# and full labels (e.g. "Credit Card Fraud") in others.
# ---------------------------------------------------------------------------

FTC_THEFT_TYPE_MAP = {
    # Bank fraud — abbreviated (2017+ CSV) and footnoted (2009–2010 Excel)
    "Bank":                                     "Bank Fraud",
    "Bank Account":                             "Bank Fraud",
    "Bank Fraud2":                              "Bank Fraud",        # 2009–2010 footnote marker

    # Credit card — abbreviated (2017+ CSV)
    "Credit Card":                              "Credit Card Fraud",

    # Employment / tax — label changed across years
    "Employment or Tax-Related":                "Employment or Tax-Related Fraud",   # 2017+ CSV abbreviated
    "Employment-Related Fraud":                 "Employment or Tax-Related Fraud",   # 2009–2015 Excel
    "Employment- or Tax-Related Fraud":         "Employment or Tax-Related Fraud",   # 2016 Excel

    # Government documents / benefits — abbreviated (2017+ CSV)
    "Government Documents or Benefits":         "Government Documents or Benefits Fraud",

    # Loan / lease — label changed across years
    "Loan or Lease":                            "Loan or Lease Fraud",               # 2017+ CSV abbreviated
    "Loan Fraud":                               "Loan or Lease Fraud",               # 2009–2015 Excel

    # Phone / utilities — abbreviated (2017+ CSV)
    "Phone or Utilities":                       "Phone or Utilities Fraud",

    # Other — consolidate pre-2017 "Other" with post-2017 "Other Identity Theft"
    "Other":                                    "Other Identity Theft",
    "Other Identity Theft":                     "Other Identity Theft",

    # Attempted Identity Theft — present in pre-2017 Excel, not in 2017+ CSV
    # Kept as-is rather than merged into Other; can be filtered in analysis
    "Attempted Identity Theft":                 "Attempted Identity Theft",
}
