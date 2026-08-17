import sys
import json
import logging
import re
import pandas as pd
from pathlib import Path
from datetime import date

logger  = logging.getLogger(__name__)

PROJECT_ROOT    = Path(__file__).resolve().parent.parent
PROFILES_DIR    = PROJECT_ROOT / "data" / "profiles"

def generalize_pattern(value: str) -> str:
    pattern = re.sub(r"\d+", "D", value)
    pattern = re.sub(r"[A-Za-z]+", "A", pattern)
    return pattern

CURRENCY_SYMBOLS = ["$", ","]

def test_numeric(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").notna()

def test_numeric_currency(values: pd.Series) -> pd.Series:
    stripped = values
    for symbol in CURRENCY_SYMBOLS: 
        stripped = stripped.str.replace(symbol, "", regex=False)

    #converts negative values formatted as "($250)" into "-250"
    stripped = stripped.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(stripped, errors="coerce").notna()

def test_numeric_percentage(values: pd.Series) -> pd.Series:
    stripped = values.str.replace("%", "", regex=False)
    return pd.to_numeric(stripped, errors="coerce").notna()

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y"]

def test_date(values: pd.Series) -> pd.Series:
    matched = pd.Series(False, index=values.index)
    for fmt in DATE_FORMATS:
        matched |= pd.to_datetime(values, format=fmt, errors="coerce").notna()
    return matched

BOOLEAN_VALUES = {"true", "false", "y", "n", "yes", "no", "1", "0"}

def test_boolean(values: pd.Series) -> pd.Series:
    return values.str.lower().isin(BOOLEAN_VALUES)
     

TYPE_TESTS = {
    "numeric":              test_numeric,
    "numeric_currency":     test_numeric_currency,
    "numeric_percentage":   test_numeric_percentage,
    "date":                 test_date,
    "boolean":              test_boolean,
}

def build_pattern_dict(values: pd.Series) -> dict:
    patterns    = {}
    for v in values:
        p = generalize_pattern(v)
        if p not in patterns:
            patterns[p] = {"count": 0, "sample": v}
        patterns[p]["count"] += 1
    return patterns

def test_column_types(values: pd.Series, row_count: int) -> dict:
    is_null                 = values.isna()
    null_count              = int(is_null.sum())
    non_null                = values[~is_null].astype(str)
    is_whitespace           = non_null.str.strip() == ""
    whitespace_only_count   = int(is_whitespace.sum())
    non_blank               = non_null[~is_whitespace]
    non_blank_count         = len(non_blank)

    result = {
        "null":               {"count": null_count, "rate": round(null_count / row_count, 4)},
        "whitespace_only":    {"count": whitespace_only_count, "rate": round(whitespace_only_count / row_count, 4)},
        "non_blank":          {"count": non_blank_count, "rate": round(non_blank_count / row_count, 4)},
        "tests_full":               {},
        "tests_partial":            {},
        "tests_none":               [],
    }

    if non_blank_count == 0:
        result["tests_none"] = list(TYPE_TESTS.keys())
        return result

    for test_name, test_fn in TYPE_TESTS.items():
        matched_mask    = test_fn(non_blank)
        matched_count   = int(matched_mask.sum())
        rate            = matched_count / non_blank_count

        if rate == 0.0:
            result["tests_none"].append(test_name)
        elif rate == 1.0:
            result["tests_full"][test_name] = {
                "patterns": build_pattern_dict(non_blank[matched_mask])
            }
        else:
            success_patterns    = build_pattern_dict(non_blank[matched_mask])
            failure_patterns    = build_pattern_dict(non_blank[~matched_mask])

            result["tests_partial"][test_name] = {
                "match_rate": {"rate": round(rate, 4), "matched": matched_count},
                "success_patterns": success_patterns,
                "failure_patterns": failure_patterns,
            }

    return result