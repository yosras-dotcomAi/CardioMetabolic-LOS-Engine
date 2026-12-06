"""Read a cohort CSV into Patient records, with clear row-level error messages."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import pandas as pd

from los_engine import Patient, estimate_los

REQUIRED = ["procedure", "age", "diabetes", "cardiac_history", "bmi"]
_TRUTHY = {"1": True, "0": False, "yes": True, "no": False, "true": True, "false": False}


def _flag(value: object, column: str) -> bool:
    key = str(value).strip().lower().removesuffix(".0")
    if key not in _TRUTHY:
        raise ValueError(f"{column} must be 0/1 or yes/no (got {value!r})")
    return _TRUTHY[key]


def parse_cohort(df: pd.DataFrame, need_actual: bool = False
                 ) -> Tuple[List[Tuple[Patient, Optional[float]]], List[str]]:
    """Return (records, problems). Bad rows are skipped and described; missing columns raise."""
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    needed = REQUIRED + (["actual_los"] if need_actual else [])
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"Missing column(s): {', '.join(missing)}.")
    records, problems = [], []
    for i, r in df.iterrows():
        try:
            patient = Patient(str(r["procedure"]).strip(), float(r["age"]),
                              _flag(r["diabetes"], "diabetes"),
                              _flag(r["cardiac_history"], "cardiac_history"), float(r["bmi"]))
            estimate_los(patient)  # validates procedure, age and BMI
            actual = None
            if need_actual:
                actual = float(r["actual_los"])
                if math.isnan(actual) or not (0 <= actual <= 365):
                    raise ValueError("actual_los must be between 0 and 365 days")
            records.append((patient, actual))
        except Exception as exc:  # report the row and carry on
            problems.append(f"Row {i + 2}: {exc}")
    return records, problemsco
