import pandas as pd
import pytest

from cohort_io import parse_cohort


def _df(**over):
    base = {"procedure": ["Elective PCI", "Primary PCI (STEMI)"], "age": [58, 71],
            "diabetes": [0, "yes"], "cardiac_history": [1.0, "No"], "bmi": [26.1, 33.4],
            "actual_los": [1, 4]}
    base.update(over)
    return pd.DataFrame(base)


def test_valid_rows_are_read_with_flexible_flags():
    records, problems = parse_cohort(_df())
    assert problems == [] and len(records) == 2
    first, second = records[0][0], records[1][0]
    assert (first.diabetes, first.cardiac_history) == (False, True)
    assert (second.diabetes, second.cardiac_history) == (True, False)


def test_column_names_are_case_and_space_insensitive():
    df = _df().rename(columns={"procedure": " Procedure ", "bmi": "BMI"})
    records, problems = parse_cohort(df)
    assert len(records) == 2 and problems == []


def test_missing_column_raises_with_its_name():
    with pytest.raises(ValueError, match="bmi"):
        parse_cohort(_df().drop(columns=["bmi"]))


def test_actual_los_only_required_when_asked():
    df = _df().drop(columns=["actual_los"])
    assert len(parse_cohort(df)[0]) == 2
    with pytest.raises(ValueError, match="actual_los"):
        parse_cohort(df, need_actual=True)


def test_bad_rows_are_skipped_and_described():
    df = _df(procedure=["CABG", "Primary PCI (STEMI)"], age=[58, "abc"])
    records, problems = parse_cohort(df)
    assert records == [] and len(problems) == 2
    assert problems[0].startswith("Row 2:") and "CABG" in problems[0]
    assert problems[1].startswith("Row 3:")


def test_unreadable_flag_gets_a_clear_message():
    records, problems = parse_cohort(_df(diabetes=["maybe", 0]))
    assert len(records) == 1 and "diabetes must be 0/1 or yes/no" in problems[0]


@pytest.mark.parametrize("bad", [-2, 999, float("nan")])
def test_invalid_actual_los_row_is_skipped(bad):
    records, problems = parse_cohort(_df(actual_los=[bad, 3]), need_actual=True)
    assert len(records) == 1 and "actual_los" in problems[0]


def test_actual_values_are_returned_as_floats():
    records, _ = parse_cohort(_df(), need_actual=True)
    assert [a for _, a in records] == [1.0, 4.0]
