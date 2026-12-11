"""Feature engineering for transaction data.

All features are leak-safe: they use only historical information and never
include identifiers (nameOrig/nameDest) or leakage fields (isFlaggedFraud).
"""
