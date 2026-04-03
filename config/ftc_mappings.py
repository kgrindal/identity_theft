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
    # Bank fraud
    "Bank":                                     "Bank Fraud",
    "Bank Account":                             "Bank Fraud",

    # Credit card
    "Credit Card":                              "Credit Card Fraud",

    # Employment / tax
    "Employment or Tax-Related":                "Employment or Tax-Related Fraud",

    # Government documents / benefits
    "Government Documents or Benefits":         "Government Documents or Benefits Fraud",

    # Loan / lease
    "Loan or Lease":                            "Loan or Lease Fraud",

    # Phone / utilities
    "Phone or Utilities":                       "Phone or Utilities Fraud",

    # Other — already canonical, included for completeness
    "Other Identity Theft":                     "Other Identity Theft",
}
