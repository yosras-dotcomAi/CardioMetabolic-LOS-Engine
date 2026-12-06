"""Length-of-stay (LOS) calculator for cardiac catheterisation planning.

What it does
  Takes patient data (procedure type, age, diabetes, prior cardiac history, BMI)
  and returns an expected LOS as a RANGE (low, base, high), plus the extra bed
  days a group of patients would need.

What it is NOT
  It is not a validated clinical tool and not medical advice. Every number is
  tagged with how well it is supported:
    "published"       a published figure is used (source named)
    "direction only"  studies support the direction of the effect, but the size
                      in days is an assumption
    "assumption"      no published figure was found; replace with your unit's data

How LOS is calculated
  LOS = baseline for the procedure
        + age modifier + diabetes modifier + cardiac-history modifier + BMI modifier
  floored at zero days. Each term has a low, base and high value, so the result is
  a range. Edit the defaults, or pass your own Assumptions, to test "what if" cases.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Dict, Iterable, List, Tuple

Triple = Tuple[float, float, float]  # (low, base, high) in days

PUBLISHED = "published"
DIRECTION = "direction only"
ASSUMPTION = "assumption"


@dataclass(frozen=True)
class Param:
    """One LOS term with a low, base and high value and an evidence label."""
    low: float
    base: float
    high: float
    evidence: str
    source: str

    def as_triple(self) -> Triple:
        return (self.low, self.base, self.high)

    def with_base(self, new_base: float) -> "Param":
        """Move the base value but keep the same spread (offsets) around it."""
        return replace(self, low=new_base + (self.low - self.base),
                       base=new_base, high=new_base + (self.high - self.base))


# ---------------------------------------------------------------- BMI categories
@dataclass(frozen=True)
class BMITier:
    """WHO adult BMI category. `upper` is exclusive, so there are no gaps between tiers."""
    name: str
    lower: float
    upper: float


TIERS: Tuple[BMITier, ...] = (
    BMITier("Underweight", 0.0, 18.5),
    BMITier("Normal weight", 18.5, 25.0),
    BMITier("Overweight", 25.0, 30.0),
    BMITier("Obesity Class I", 30.0, 35.0),
    BMITier("Obesity Class II", 35.0, 40.0),
    BMITier("Obesity Class III", 40.0, math.inf),
)
TIER_NAMES = [t.name for t in TIERS]

# ---------------------------------------------------------------- procedure baselines
PROCEDURES: Dict[str, Param] = {
    "Elective PCI": Param(
        0.5, 1.0, 2.0, ASSUMPTION,
        "Assumption. Same-day discharge after elective PCI is feasible: 14.0% of 819,091 US "
        "patients in 2009 to 2017, rising from 4.5% to 28.6% (NCDR CathPCI Registry). "
        "Replace with your unit's data."),
    "Primary PCI (STEMI)": Param(
        2.5, 3.6, 4.0, PUBLISHED,
        "Base 3.6 days (2009) and high 4.0 days (2005): mean LOS after primary PCI, "
        "CathPCI Registry (Am Heart J 2011;162:1052-61). The low value is an assumption "
        "for a fast-track pathway."),
}

# ---------------------------------------------------------------- modifiers (days added)
AGE_BANDS: Dict[str, Param] = {
    "Under 65": Param(0.0, 0.0, 0.0, ASSUMPTION, "Reference group."),
    "65 to 74": Param(0.0, 0.2, 0.5, DIRECTION,
                      "Older patients are over-represented in long stays (ESC 2026 abstract, "
                      "EHJ Acute CardioVascular Care). Size in days is an assumption."),
    "75 and over": Param(0.2, 0.5, 1.0, DIRECTION,
                         "Same evidence as above. Size in days is an assumption."),
}
DIABETES = Param(0.0, 0.3, 0.6, DIRECTION,
                 "Diabetes is more frequent in long-stay groups (ESC 2026 abstract). "
                 "Size in days is an assumption.")
CARDIAC_HISTORY = Param(0.0, 0.3, 0.8, DIRECTION,
                        "Heart failure and related history are more frequent in long-stay "
                        "groups (ESC 2026 abstract). Size in days is an assumption.")

# BMI presets: the evidence on BMI and LOS after PCI does not support "higher BMI = longer stay".
NEUTRAL = "Neutral (no BMI effect)"
CTO_REGISTRY = "CTO-PCI registry pattern (extrapolated)"
ORIGINAL = "Original tier assumptions (not evidence-based)"

_zero = Param(0.0, 0.0, 0.0, ASSUMPTION, "No BMI effect applied.")
_pub_src = ("PROGRESS-CTO registry (8,401 CTO-PCI patients): mean stay 1.5 days in overweight "
            "or obese patients against 1.8 days with normal BMI. That is one registry of complex "
            "elective cases, applied here to all PCI including STEMI, which the study does not "
            "cover, so it is direction only. A national inpatient sample study reported larger "
            "reductions. Observational data, so not proof of cause.")
_pub = Param(-0.5, -0.3, 0.0, DIRECTION, _pub_src)
_orig_days = {"Underweight": 1.2, "Normal weight": 0.0, "Overweight": 0.5,
              "Obesity Class I": 1.5, "Obesity Class II": 2.3, "Obesity Class III": 3.8}
_orig_src = ("The original tier assumptions of this project. They are NOT supported by the "
             "published PCI literature found, which points the other way.")

BMI_PRESETS: Dict[str, Dict[str, Param]] = {
    NEUTRAL: {n: _zero for n in TIER_NAMES},
    CTO_REGISTRY: {"Underweight": _zero, "Normal weight": _zero,
                    **{n: _pub for n in TIER_NAMES[2:]}},
    ORIGINAL: {n: Param(d * 0.5, d, d * 1.5, ASSUMPTION, _orig_src) for n, d in _orig_days.items()},
}
# Only used with the ORIGINAL preset: extra days for BMI 30+ with cardiac history.
ORIGINAL_INTERACTION = Param(0.5, 1.0, 1.5, ASSUMPTION, _orig_src)


@dataclass(frozen=True)
class Assumptions:
    """All LOS terms in one place. Replace any field to test a scenario."""
    procedures: Dict[str, Param] = field(default_factory=lambda: dict(PROCEDURES))
    age_bands: Dict[str, Param] = field(default_factory=lambda: dict(AGE_BANDS))
    diabetes: Param = DIABETES
    cardiac_history: Param = CARDIAC_HISTORY
    bmi_preset: str = NEUTRAL
    bmi_terms: Dict[str, Param] = field(default_factory=lambda: dict(BMI_PRESETS[NEUTRAL]))

    @classmethod
    def with_preset(cls, preset: str) -> "Assumptions":
        if preset not in BMI_PRESETS:
            raise ValueError(f"Unknown BMI preset: {preset!r}.")
        return cls(bmi_preset=preset, bmi_terms=dict(BMI_PRESETS[preset]))

    @property
    def uses_interaction(self) -> bool:
        return self.bmi_preset == ORIGINAL


# ---------------------------------------------------------------- patient helpers
def calculate_bmi(weight_kg: float, height_cm: float) -> float:
    """Calculate Body Mass Index (kg/m2), rounded to 2 decimals."""
    if not (10 <= weight_kg <= 500):
        raise ValueError("Weight must be between 10 and 500 kg.")
    if not (50 <= height_cm <= 250):
        raise ValueError("Height must be between 50 and 250 cm.")
    return round(weight_kg / ((height_cm / 100.0) ** 2), 2)


def classify_bmi(bmi: float) -> BMITier:
    """Return the WHO tier for a BMI value."""
    if not (bmi > 0) or math.isnan(bmi):
        raise ValueError("BMI must be a positive number.")
    for tier in TIERS:
        if tier.lower <= bmi < tier.upper:
            return tier
    raise ValueError(f"No tier found for BMI {bmi}.")  # unreachable for valid input


def age_band(age: float) -> str:
    """Age band used by the age modifier. 65 and 75 belong to the older band."""
    if not (0 < age <= 120) or math.isnan(age):
        raise ValueError("Age must be between 1 and 120 years.")
    if age < 65:
        return "Under 65"
    if age < 75:
        return "65 to 74"
    return "75 and over"


@dataclass(frozen=True)
class Patient:
    procedure: str
    age: float
    diabetes: bool
    cardiac_history: bool
    bmi: float


def _add(a: Triple, b: Triple) -> Triple:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


# ---------------------------------------------------------------- calculation
def estimate_los(patient: Patient, assumptions: Assumptions | None = None) -> Dict[str, object]:
    """Expected LOS for one patient as (low, base, high) days, with a breakdown by factor."""
    a = assumptions or Assumptions()
    if patient.procedure not in a.procedures:
        raise ValueError(f"Unknown procedure: {patient.procedure!r}. Choose from {list(a.procedures)}.")
    tier = classify_bmi(patient.bmi)
    band = age_band(patient.age)

    parts: List[Tuple[str, Param]] = [
        (f"Baseline: {patient.procedure}", a.procedures[patient.procedure]),
        (f"Age: {band}", a.age_bands[band]),
        (f"BMI: {tier.name}", a.bmi_terms[tier.name]),
    ]
    if patient.diabetes:
        parts.append(("Diabetes", a.diabetes))
    if patient.cardiac_history:
        parts.append(("Prior cardiac history", a.cardiac_history))
    if a.uses_interaction and patient.cardiac_history and patient.bmi >= 30.0:
        parts.append(("BMI 30+ with cardiac history", ORIGINAL_INTERACTION))

    total: Triple = (0.0, 0.0, 0.0)
    for _, p in parts:
        total = _add(total, p.as_triple())
    low, base, high = (max(0.0, round(v, 2)) for v in total)
    return {
        "low": low, "base": base, "high": high,
        "bmi_category": tier.name, "age_band": band,
        "breakdown": [{"Factor": name, "Low": p.low, "Base": p.base, "High": p.high,
                       "Evidence": p.evidence} for name, p in parts],
    }


def estimate_cohort(patients: Iterable[Patient], assumptions: Assumptions | None = None,
                    period_days: float = 30.0) -> Dict[str, object]:
    """Total bed days for a group of patients, as a range, and the beds that implies."""
    if period_days <= 0:
        raise ValueError("period_days must be above zero.")
    totals = [0.0, 0.0, 0.0]
    n = 0
    for p in patients:
        r = estimate_los(p, assumptions)
        totals[0] += r["low"]
        totals[1] += r["base"]
        totals[2] += r["high"]
        n += 1
    return {
        "patients": n,
        "bed_days_low": round(totals[0], 1), "bed_days_base": round(totals[1], 1),
        "bed_days_high": round(totals[2], 1),
        "mean_los_base": round(totals[1] / n, 2) if n else 0.0,
        "beds_occupied_base": round(totals[1] / period_days, 1),
        "beds_occupied_low": round(totals[0] / period_days, 1),
        "beds_occupied_high": round(totals[2] / period_days, 1),
    }


def expected_los_for_mix(shares: Dict[str, Dict[str, float]], diabetes_share: float,
                         cardiac_share: float, assumptions: Assumptions | None = None) -> Triple:
    """Expected LOS per admission for a unit's case mix (shares as fractions, assumed independent).

    shares = {"procedure": {...}, "age": {...}, "bmi": {...}}, each summing to 1.
    Uses averages, so it matches the patient-level result when no patient hits the zero floor.
    """
    a = assumptions or Assumptions()
    for key in ("procedure", "age", "bmi"):
        total = sum(shares[key].values())
        if not math.isclose(total, 1.0, abs_tol=1e-6):
            raise ValueError(f"The {key} shares must add up to 1 (they add up to {total:.3f}).")
    if not (0 <= diabetes_share <= 1 and 0 <= cardiac_share <= 1):
        raise ValueError("Diabetes and cardiac shares must be between 0 and 1.")

    out: Triple = (0.0, 0.0, 0.0)
    scale = lambda p, w: tuple(w * v for v in p.as_triple())  # noqa: E731
    for name, w in shares["procedure"].items():
        out = _add(out, scale(a.procedures[name], w))
    for name, w in shares["age"].items():
        out = _add(out, scale(a.age_bands[name], w))
    for name, w in shares["bmi"].items():
        out = _add(out, scale(a.bmi_terms[name], w))
    out = _add(out, scale(a.diabetes, diabetes_share))
    out = _add(out, scale(a.cardiac_history, cardiac_share))
    if a.uses_interaction:
        obese_share = sum(w for n, w in shares["bmi"].items()
                          if next(t for t in TIERS if t.name == n).lower >= 30.0)
        out = _add(out, scale(ORIGINAL_INTERACTION, obese_share * cardiac_share))
    return tuple(round(v, 3) for v in out)  # type: ignore[return-value]


def compare_with_actual(records: Iterable[Tuple[Patient, float]],
                        assumptions: Assumptions | None = None) -> Dict[str, object]:
    """Check the engine against actual stays (a check, not a calibration: nothing is refitted).

    records = (patient, actual_los_days) pairs. Errors are predicted minus actual, so a
    positive bias means the engine overestimates. Coverage is the share of patients whose
    actual stay falls inside the engine's low-to-high range. It is NOT a confidence level.
    """
    rows = []
    for patient, actual in records:
        if actual is None or math.isnan(actual) or not (0 <= actual <= 365):
            raise ValueError("Actual LOS must be a number between 0 and 365 days.")
        r = estimate_los(patient, assumptions)
        rows.append({"procedure": patient.procedure, "actual": float(actual),
                     "low": r["low"], "base": r["base"], "high": r["high"],
                     "error": round(r["base"] - actual, 2),
                     "within_range": r["low"] <= actual <= r["high"]})
    if not rows:
        raise ValueError("No patients to compare.")
    n = len(rows)
    errors = [row["error"] for row in rows]
    return {
        "patients": n,
        "mean_actual": round(sum(r["actual"] for r in rows) / n, 2),
        "mean_predicted": round(sum(r["base"] for r in rows) / n, 2),
        "bias": round(sum(errors) / n, 2),
        "mae": round(sum(abs(e) for e in errors) / n, 2),
        "rmse": round(math.sqrt(sum(e * e for e in errors) / n), 2),
        "coverage_pct": round(100 * sum(r["within_range"] for r in rows) / n, 1),
        "rows": rows,
    }


if __name__ == "__main__":
    print("=== LOS calculator: demo (illustrative patient) ===")
    demo = Patient("Primary PCI (STEMI)", age=71, diabetes=True, cardiac_history=True, bmi=33.4)
    r = estimate_los(demo)
    print(f"Expected LOS: {r['base']} days (range {r['low']} to {r['high']})")
    for row in r["breakdown"]:
        print(f"  {row['Factor']:<32} {row['Base']:+.1f}  [{row['Evidence']}]")
    cohort = [Patient("Elective PCI", 58, False, False, 26.1), Patient("Elective PCI", 67, True, False, 31.0),
              Patient("Primary PCI (STEMI)", 62, False, False, 28.4), demo,
              Patient("Elective PCI", 79, True, True, 24.0), Patient("Primary PCI (STEMI)", 49, False, False, 22.8)]
    s = estimate_cohort(cohort)
    print(f"\nCohort of {s['patients']}: {s['bed_days_base']} bed days "
          f"(range {s['bed_days_low']} to {s['bed_days_high']}), "
          f"mean LOS {s['mean_los_base']} days")
