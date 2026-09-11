import re
import csv
import pandas as pd
from pathlib import Path

PROJECT_ROOT    = Path(__file__).resolve().parent.parent
PROFILES_DIR    = PROJECT_ROOT / "data" / "profiles"

def generalize_pattern(value: str) -> str:
    pattern = re.sub(r"\d+", "D", value)
    pattern = re.sub(r"[A-Za-z]+", "A", pattern)
    return pattern

CURRENCY_CHARS = ["$", ","]

def test_numeric(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").notna()

def test_numeric_currency(values: pd.Series) -> pd.Series:
    stripped = values.copy()
    for character in CURRENCY_CHARS: 
        stripped = stripped.str.replace(character, "", regex=False)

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
    for v in values.astype(str):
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

    column_result = {
        "null":               {"count": null_count, "rate": round(null_count / row_count, 4)},
        "whitespace_only":    {"count": whitespace_only_count, "rate": round(whitespace_only_count / row_count, 4)},
        "non_blank":          {"count": non_blank_count, "rate": round(non_blank_count / row_count, 4)},
        "tests_full":               {},
        "tests_partial":            {},
        "tests_none":               [],
    }

    if non_blank_count == 0:
        column_result["tests_none"] = list(TYPE_TESTS.keys())
        return column_result

    for test_name, test_fn in TYPE_TESTS.items():
        matched_mask    = test_fn(non_blank)
        matched_count   = int(matched_mask.sum())
        rate            = matched_count / non_blank_count

        if rate == 0.0:
            column_result["tests_none"].append(test_name)
        elif rate == 1.0:
            column_result["tests_full"][test_name] = {
                "patterns": build_pattern_dict(non_blank[matched_mask])
            }
        else:
            success_patterns    = build_pattern_dict(non_blank[matched_mask])
            failure_patterns    = build_pattern_dict(non_blank[~matched_mask])

            column_result["tests_partial"][test_name] = {
                "match_rate": {"rate": round(rate, 4), "matched": matched_count},
                "success_patterns": success_patterns,
                "failure_patterns": failure_patterns,
            }

    return column_result

STRUCTURE_TEST_SAMPLE_CAP   = 10
ENCODING_CANDIDATES         = ["utf-8", "cp1252"]

class EncodingDetectionError(Exception):
    def __init__(self, failures: list):
        self.failures   = failures
        attempted       = [f["encoding"] for f in failures]
        super().__init__(f"All encodings failed: {attempted}")

class EmptyFileError(Exception):
    def __init__(self):
        super().__init__("File contains no rows")

class HeaderOnlyFileError(Exception):
    def __init__(self):
        super().__init__("File contains header only")

def detect_encoding(file_path: Path) -> str:
    with open(file_path, "rb") as f:
        raw = f.read()

    failures = []
    for encoding in ENCODING_CANDIDATES:
        try:
            raw.decode(encoding)
            return encoding
        except UnicodeDecodeError as e:
            failures.append({"encoding": encoding, "error": str(e)})
            continue
    raise EncodingDetectionError(failures)

def read_csv_rows(file_path: Path, encoding: str):
    with open(file_path, "r", newline="", encoding=encoding) as f:
        reader = csv.reader(f)
        for row in reader:
            yield row, reader.line_num

def test_ragged_row(row: list, header: list, expected_field_count: int) -> dict | None:
    row_length = len(row)
    if row_length and row_length != expected_field_count:
        return {"field_count_deviance": row_length - expected_field_count}
    return None

def test_repeated_header_row(row: list, header: list, expected_field_count: int) -> dict | None:
    if [v.strip() for v in row] == header:
        return {}
    return None

def test_blank_row(row: list, header: list, expected_field_count: int) -> dict | None:
    if all(v.strip() == "" for v in row):
        return {}
    return None

ROW_TESTS = {
    "blank_rows":           test_blank_row,
    "ragged_rows":          test_ragged_row,
    "repeated_header_rows": test_repeated_header_row
}

def check_duplicate_columns(header: list) -> dict:
    header_positions = {}
    for idx, header_name in enumerate(header):
        header_positions.setdefault(header_name, []).append(idx)

    duplicate_headers = {
        name: positions
        for name, positions in header_positions.items()
        if len(positions) > 1
    }

    return {
        "detected":     len(duplicate_headers) > 0,
        "duplicates":   duplicate_headers,
    }

def _structure_error(e: Exception, **extra) -> dict:
    return {
        "structure_status": {
            "success":      False,
            "error_type":   type(e).__name__,
            "error":        str(e),
            **extra,
        }
    }

def _encoding_error(e: EncodingDetectionError) -> dict:
    return _structure_error(e, attempted_encodings=e.failures)

def get_file_structure(file_path: Path) -> dict:
    try:
        encoding = detect_encoding(file_path)
    except EncodingDetectionError as e:
        return _encoding_error(e)
    except (csv.Error, OSError) as e:
        return _structure_error(e)

    try:
        row_generator = read_csv_rows(file_path, encoding)

        try:
            header, _ = next(row_generator)
        except StopIteration:
            return _structure_error(EmptyFileError())

        expected_field_count    = len(header)
        accumulators            = {name: {"count": 0, "samples": []} for name in ROW_TESTS}
        total_rows              = 0

        for row, line_number in row_generator:
            total_rows += 1
            for name, test_fn in ROW_TESTS.items():
                row_result = test_fn(row, header, expected_field_count)
                if row_result is not None:
                    acc = accumulators[name]
                    acc["count"] += 1
                    if len(acc["samples"]) < STRUCTURE_TEST_SAMPLE_CAP:
                        acc["samples"].append({"line_number": line_number, **row_result})

    except (csv.Error, OSError) as e:
        return _structure_error(e)

    if total_rows == 0:
        return _structure_error(HeaderOnlyFileError())

    structure_result: dict[str, object] = {
        "structure_status": {"success": True},
        "encoding_used":    encoding,
        "total_rows":       total_rows,
    }

    findings = {}
    for name in ROW_TESTS:
        acc = accumulators[name]
        findings[name] = {
            "detected": acc["count"] > 0,
            "count":    acc["count"],
            "samples":  acc["samples"],
        }

    structure_result["duplicate_column_names"] = check_duplicate_columns(header)

    return {**structure_result, "file_structure": findings}

def profile_dataset(file_path: Path) -> dict:
    structure_result = get_file_structure(file_path)

    if not structure_result["structure_status"]["success"]:
        return {"dataset": str(file_path), **structure_result}

    encoding    = structure_result["encoding_used"]
    row_count   = structure_result["total_rows"]

    try:
        df = pd.read_csv(file_path, dtype=str, encoding=encoding, on_bad_lines="skip")
    except Exception as e:
        return {
            "dataset": str(file_path),
            **structure_result,
            "columns_status": {
                "success":      False,
                "error_type":   type(e).__name__,
                "error":        str(e),
            },
        }

    columns = {}
    for column_name in df.columns:
        columns[column_name] = test_column_types(df[column_name], row_count)

    return {
        "dataset": str(file_path),
        **structure_result,
        "columns_status": {"success": True},
        "columns": columns,
    }