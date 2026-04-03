"""
config/ic3_mappings.py — IC3 crime type canonical mappings

Edit this file to:
  - Consolidate crime type labels that changed names across years
  - Add new crime types as IC3 updates their categories
  - Adjust the descriptor list if IC3 adds/removes descriptor categories

Used by: normalize.py
"""

# ---------------------------------------------------------------------------
# Crime type consolidation
#
# Maps raw source labels → canonical label.
# Any raw label NOT in this dict is kept as-is.
#
# Format: "Raw label from HTML": "Canonical label"
# ---------------------------------------------------------------------------

IC3_CRIME_TYPE_MAP = {
    # Overpayment variants
    "419/Overpayment":                          "Overpayment",

    # Business Email Compromise
    "BEC/EAC":                                  "BEC",

    # Confidence / Romance fraud
    "Confidence Fraud/Romance":                 "Confidence/Romance",

    # Data breach (corporate vs. generic merged in later years)
    "Corporate Data Breach":                    "Data Breach",

    # Credit card fraud
    "Credit Card Fraud":                        "Credit Card/Check Fraud",

    # Denial of Service
    "Denial of Service/TDos":                   "Denial of Service",

    # Harassment (split into two categories in later years — map old to new)
    "Harassment/Threats of Violence":           "Harassment/Stalking",

    # Lottery/Sweepstakes
    "Lottery/Sweepstakes":                      "Lottery/Sweepstakes/Inheritance",

    # Malware family (consolidated progressively)
    "Malware/Scareware":                        "Malware",
    "Malware/Scareware/Virus":                  "Malware",
    "Virus":                                    "Malware",

    # Phishing family
    "Phishing/Vishing/Smishing/Pharming":       "Phishing/Spoofing",
    "Phishing":                                 "Phishing/Spoofing",

    # Real estate
    "Real Estate/Rental":                       "Real Estate",

    # Terrorism / threats (split into two categories in later years)
    "Terrorism":                                "Threats of Violence",
    "Terrorism/Threats of Violence":            "Threats of Violence",

    # Cryptocurrency (descriptor: Virtual Currency renamed)
    "Virtual Currency":                         "Cryptocurrency",
}


# ---------------------------------------------------------------------------
# Descriptor categories
#
# These appear after the "Descriptors*" separator in each IC3 state report.
# They are NOT included in state victim/loss totals — they represent the
# medium or tool used to facilitate a separately-reported crime.
#
# In normalize.py, rows matching these canonical labels get is_descriptor=True.
# ---------------------------------------------------------------------------

IC3_DESCRIPTORS = {
    "Social Media",
    "Cryptocurrency",
    "Cryptocurrency Wallet",
}
