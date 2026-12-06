import math

import pytest

from los_engine import (AGE_BANDS, BMI_PRESETS, NEUTRAL, ORIGINAL, PROCEDURES, CTO_REGISTRY,
                        TIER_NAMES, TIERS, Assumptions, Patient, age_band, calculate_bmi,
                        classify_bmi, compare_with_actual, estimate_cohort, estimate_los,
                        expected_los_for_mix)

ELECTIVE = "Elective PCI"
STEMI = "Primary PCI (STEMI)"


# ---------------------------------------------------------------- BMI
@pytest.mark.parametrize("bmi, expected", [
    (18.49, "Underweight"), (18.5, "Normal weight"), (24.99, "Normal weight"),
    (25.0, "Overweight"), (29.95, "Overweight"), (30.0, "Obesity Class I"),
    (34.95, "Obesity Class I"), (35.0, "Obesity Class II"),
    (39.95, "Obesity Class II"), (40.0, "Obesity Class III"), (55.0, "Obesity Class III"),
])
def test_bmi_boundaries_have_no_gaps(bmi, expected):
    assert classify_bmi(bmi).name == expected


def test_tiers_are_contiguous():
    for a, b in zip(TIERS, TIERS[1:]):
        assert a.upper == b.lower
    assert TIERS[0].lower == 0 and math.isinf(TIERS[-1].upper)


def test_calculate_bmi():
    assert calculate_bmi(70, 175) == 22.86


@pytest.mark.parametrize("w, h", [(0, 170), (70, 0), (-5, 170), (5, 170), (70, 20), (70, 400)])
def test_invalid_bmi_inputs_raise(w, h):
    with pytest.raises(ValueError):
        calculate_bmi(w, h)


@pytest.mark.parametrize("bad", [0, -3, float("nan")])
def test_invalid_bmi_value_raises(bad):
    with pytest.raises(ValueError):
        classify_bmi(bad)


# ---------------------------------------------------------------- age bands
@pytest.mark.parametrize("age, band", [
    (30, "Under 65"), (64.9, "Under 65"), (65, "65 to 74"), (74.9, "65 to 74"),
    (75, "75 and over"), (95, "75 and over"),
])
def test_age_band_boundaries(age, band):
    assert age_band(age) == band


@pytest.mark.parametrize("bad", [0, -1, 121, float("nan")])
def test_invalid_age_raises(bad):
    with pytest.raises(ValueError):
        age_band(bad)


# ---------------------------------------------------------------- patient LOS
def test_baseline_only_matches_procedure_base():
    r = estimate_los(Patient(STEMI, 50, False, False, 22.0))
    assert r["base"] == PROCEDURES[STEMI].base == 3.6
    assert r["low"] == PROCEDURES[STEMI].low and r["high"] == PROCEDURES[STEMI].high


def test_stemi_stays_longer_than_elective_for_same_patient():
    e = estimate_los(Patient(ELECTIVE, 60, False, False, 24.0))["base"]
    s = estimate_los(Patient(STEMI, 60, False, False, 24.0))["base"]
    assert s > e


def test_modifiers_add_their_base_days():
    plain = estimate_los(Patient(ELECTIVE, 50, False, False, 22.0))["base"]
    older = estimate_los(Patient(ELECTIVE, 80, False, False, 22.0))["base"]
    dm = estimate_los(Patient(ELECTIVE, 50, True, False, 22.0))["base"]
    cardiac = estimate_los(Patient(ELECTIVE, 50, False, True, 22.0))["base"]
    assert round(older - plain, 2) == AGE_BANDS["75 and over"].base
    assert round(dm - plain, 2) == 0.3
    assert round(cardiac - plain, 2) == 0.3


@pytest.mark.parametrize("proc", [ELECTIVE, STEMI])
@pytest.mark.parametrize("preset", list(BMI_PRESETS))
def test_range_is_ordered(proc, preset):
    r = estimate_los(Patient(proc, 78, True, True, 41.0), Assumptions.with_preset(preset))
    assert 0 <= r["low"] <= r["base"] <= r["high"]


def test_los_never_negative():
    a = Assumptions.with_preset(CTO_REGISTRY)
    a = Assumptions(procedures={ELECTIVE: PROCEDURES[ELECTIVE].with_base(0.1), STEMI: PROCEDURES[STEMI]},
                    bmi_preset=CTO_REGISTRY, bmi_terms=a.bmi_terms)
    r = estimate_los(Patient(ELECTIVE, 40, False, False, 35.0), a)
    assert r["low"] >= 0 and r["base"] >= 0


def test_neutral_preset_has_no_bmi_effect():
    lo = estimate_los(Patient(ELECTIVE, 50, False, False, 20.0))["base"]
    hi = estimate_los(Patient(ELECTIVE, 50, False, False, 45.0))["base"]
    assert lo == hi


def test_cto_registry_preset_shortens_stay_for_overweight_but_not_normal():
    a = Assumptions.with_preset(CTO_REGISTRY)
    normal = estimate_los(Patient(STEMI, 55, False, False, 22.0), a)["base"]
    obese = estimate_los(Patient(STEMI, 55, False, False, 33.0), a)["base"]
    assert round(normal - obese, 2) == 0.3


def test_original_preset_reproduces_the_old_tier_logic():
    a = Assumptions.with_preset(ORIGINAL)
    base = Patient(ELECTIVE, 50, False, False, 36.5)
    r = estimate_los(base, a)
    assert round(r["base"] - PROCEDURES[ELECTIVE].base, 2) == 2.3
    with_cardiac = estimate_los(Patient(ELECTIVE, 50, False, True, 36.5), a)
    # cardiac modifier 0.3 plus the original +1.0 day for BMI 30+ with cardiac history
    assert round(with_cardiac["base"] - r["base"], 2) == 1.3


def test_breakdown_sums_to_base_when_no_floor_applies():
    r = estimate_los(Patient(STEMI, 71, True, True, 33.4))
    assert round(sum(row["Base"] for row in r["breakdown"]), 2) == r["base"]
    assert all(row["Evidence"] in {"published", "direction only", "assumption"} for row in r["breakdown"])


def test_unknown_procedure_raises():
    with pytest.raises(ValueError):
        estimate_los(Patient("CABG", 60, False, False, 25.0))


def test_unknown_preset_raises():
    with pytest.raises(ValueError):
        Assumptions.with_preset("nope")


def test_with_base_keeps_the_spread():
    p = PROCEDURES[STEMI]
    q = p.with_base(5.0)
    assert q.base == 5.0
    assert round(q.base - q.low, 2) == round(p.base - p.low, 2)
    assert round(q.high - q.base, 2) == round(p.high - p.base, 2)


# ---------------------------------------------------------------- cohort
def test_cohort_totals_and_beds():
    pts = [Patient(ELECTIVE, 50, False, False, 22.0), Patient(STEMI, 50, False, False, 22.0)]
    s = estimate_cohort(pts, period_days=30)
    assert s["patients"] == 2
    assert s["bed_days_base"] == round(1.0 + 3.6, 1)
    assert s["bed_days_low"] <= s["bed_days_base"] <= s["bed_days_high"]
    assert s["beds_occupied_base"] == round(4.6 / 30, 1)


def test_empty_cohort_is_safe():
    s = estimate_cohort([])
    assert s["patients"] == 0 and s["mean_los_base"] == 0.0


def test_invalid_period_raises():
    with pytest.raises(ValueError):
        estimate_cohort([], period_days=0)


# ---------------------------------------------------------------- case-mix helper
def _mix(stemi=0.3, preset=NEUTRAL):
    shares = {"procedure": {ELECTIVE: 1 - stemi, STEMI: stemi},
              "age": {"Under 65": 0.5, "65 to 74": 0.3, "75 and over": 0.2},
              "bmi": {n: 1 / 6 for n in TIER_NAMES}}
    return shares


def test_mix_matches_patient_level_average():
    a = Assumptions()
    low, base, high = expected_los_for_mix(_mix(), 0.4, 0.2, a)
    # expected value of independent modifiers, computed by hand for the base column
    manual = (0.7 * 1.0 + 0.3 * 3.6) + (0.3 * 0.2 + 0.2 * 0.5) + 0.4 * 0.3 + 0.2 * 0.3
    assert round(base, 2) == round(manual, 2)
    assert low <= base <= high


def test_mix_shares_must_sum_to_one():
    bad = _mix()
    bad["procedure"] = {ELECTIVE: 0.5, STEMI: 0.3}
    with pytest.raises(ValueError):
        expected_los_for_mix(bad, 0.1, 0.1)


@pytest.mark.parametrize("d, c", [(-0.1, 0.1), (0.1, 1.5)])
def test_mix_share_bounds(d, c):
    with pytest.raises(ValueError):
        expected_los_for_mix(_mix(), d, c)


def test_cto_registry_preset_is_labelled_direction_only():
    # The registry covers CTO-PCI only, so applying it to all PCI must not be labelled "published".
    for name in ("Overweight", "Obesity Class I", "Obesity Class III"):
        assert BMI_PRESETS[CTO_REGISTRY][name].evidence == "direction only"


# ---------------------------------------------------------------- compare with actual stays
def _stemi_patient():
    return Patient(STEMI, 50, False, False, 22.0)  # engine says 3.6 days, range 2.5 to 4.0


def test_compare_perfect_match():
    out = compare_with_actual([(_stemi_patient(), 3.6)] * 4)
    assert out["bias"] == 0 and out["mae"] == 0 and out["rmse"] == 0
    assert out["coverage_pct"] == 100.0 and out["patients"] == 4


def test_compare_bias_sign_is_predicted_minus_actual():
    out = compare_with_actual([(_stemi_patient(), 2.6)] * 3)  # engine overestimates by 1 day
    assert out["bias"] == 1.0 and out["mae"] == 1.0
    out = compare_with_actual([(_stemi_patient(), 4.6)] * 3)  # engine underestimates by 1 day
    assert out["bias"] == -1.0


def test_compare_coverage_counts_actuals_inside_the_range():
    recs = [(_stemi_patient(), 3.0), (_stemi_patient(), 10.0)]  # one inside 2.5 to 4.0, one outside
    out = compare_with_actual(recs)
    assert out["coverage_pct"] == 50.0
    assert [r["within_range"] for r in out["rows"]] == [True, False]


def test_compare_range_edges_count_as_inside():
    out = compare_with_actual([(_stemi_patient(), 2.5), (_stemi_patient(), 4.0)])
    assert out["coverage_pct"] == 100.0


def test_compare_rmse_is_at_least_mae():
    out = compare_with_actual([(_stemi_patient(), 1.0), (_stemi_patient(), 6.0)])
    assert out["rmse"] >= out["mae"] > 0


@pytest.mark.parametrize("bad", [-1, float("nan"), 400, None])
def test_compare_rejects_invalid_actual_los(bad):
    with pytest.raises(ValueError):
        compare_with_actual([(_stemi_patient(), bad)])


def test_compare_needs_at_least_one_patient():
    with pytest.raises(ValueError):
        compare_with_actual([])


def test_compare_uses_the_assumptions_it_is_given():
    a = Assumptions(procedures={ELECTIVE: PROCEDURES[ELECTIVE], STEMI: PROCEDURES[STEMI].with_base(6.0)})
    out = compare_with_actual([(_stemi_patient(), 3.6)], a)
    assert out["mean_predicted"] == 6.0 and out["bias"] == 2.4
