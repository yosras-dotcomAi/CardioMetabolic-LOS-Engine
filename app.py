"""
CardioMetabolic LOS Engine: length-of-stay calculator for cardiac cath lab planning.

Enter procedure type, age, diabetes, cardiac history and BMI to get an expected
length of stay as a RANGE (low, base, high) and the bed days a group would need.
Every number is labelled "published", "direction only" or "assumption".
This is a planning tool, not medical advice.   Run locally:  streamlit run app.py
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from los_engine import (AGE_BANDS, BMI_PRESETS, CARDIAC_HISTORY, DIABETES, NEUTRAL, ORIGINAL,
                        ORIGINAL_INTERACTION, PROCEDURES, CTO_REGISTRY, TIER_NAMES, Assumptions,
                        Patient, age_band, calculate_bmi, classify_bmi, compare_with_actual,
                        estimate_cohort, estimate_los, expected_los_for_mix)
from cohort_io import parse_cohort

st.set_page_config(page_title="CardioMetabolic LOS Engine", page_icon="🫀", layout="wide")
TEAL, AMBER, GREY = "#2a9d8f", "#e9c46a", "#8d99ae"
PROCS = list(PROCEDURES)
AGES = list(AGE_BANDS)

st.title("🫀 CardioMetabolic LOS Engine")
st.warning("**Planning tool, not clinical advice.** Only some LOS values come from published data. "
           "The rest are labelled *direction only* or *assumption*. Replace them with your own "
           "unit's data before real use. No patient data is used.")

# ---------------------------------------------------------------- sidebar: assumptions
st.sidebar.header("Assumptions")
preset = st.sidebar.radio(
    "BMI effect on LOS", list(BMI_PRESETS), index=0,
    help="The registry data found do not show longer stays at higher BMI, so the default applies "
         "no BMI effect.")
if preset == ORIGINAL:
    st.sidebar.error("These are the project's original assumptions. The published PCI studies "
                     "found point the other way, so treat them as a what-if only.")
elif preset == CTO_REGISTRY:
    st.sidebar.info("Shorter stay for BMI 25 or more, taken from a CTO-PCI registry and applied to all "
                    "PCI as an extrapolation. Observational data, direction only.")

with st.sidebar.expander("Edit base values (days)"):
    st.caption("Low and high keep their spread around the base you set.")
    procs = {name: p.with_base(st.number_input(f"{name}: baseline", 0.0, 30.0, float(p.base), 0.1,
                                               key=f"proc_{name}"))
             for name, p in PROCEDURES.items()}
    ages = {name: p.with_base(st.number_input(f"Age {name}", -2.0, 10.0, float(p.base), 0.1,
                                              key=f"age_{name}"))
            for name, p in AGE_BANDS.items() if name != "Under 65"}
    ages["Under 65"] = AGE_BANDS["Under 65"]
    dm = DIABETES.with_base(st.number_input("Diabetes", -2.0, 10.0, float(DIABETES.base), 0.1, key="dm"))
    ch = CARDIAC_HISTORY.with_base(st.number_input("Prior cardiac history", -2.0, 10.0,
                                                   float(CARDIAC_HISTORY.base), 0.1, key="ch"))
    bmi_terms = {n: p.with_base(st.number_input(f"BMI {n}", -5.0, 15.0, float(p.base), 0.1,
                                                key=f"bmi_{preset}_{n}"))
                 for n, p in BMI_PRESETS[preset].items()}

A = Assumptions(procedures=procs, age_bands=ages, diabetes=dm, cardiac_history=ch,
                bmi_preset=preset, bmi_terms=bmi_terms)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Patient calculator", "Scenario planner", "Upload a cohort",
                                        "Check against actual stays", "Evidence and method"])

# ---------------------------------------------------------------- tab 1: one patient
with tab1:
    c1, c2, c3 = st.columns(3)
    proc = c1.selectbox("Procedure", PROCS)
    age = c2.number_input("Age (years)", 18, 110, 62, 1)
    c3.write("")
    dm_flag = c3.checkbox("Diabetes")
    ch_flag = c3.checkbox("Prior cardiac history")
    w1, w2 = st.columns(2)
    weight = w1.number_input("Weight (kg)", 10.0, 500.0, 85.0, 0.5)
    height = w2.number_input("Height (cm)", 50.0, 250.0, 170.0, 0.5)
    bmi = calculate_bmi(weight, height)
    res = estimate_los(Patient(proc, float(age), dm_flag, ch_flag, bmi), A)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Expected LOS", f"{res['base']:.1f} days", help="Base case.")
    m2.metric("Range", f"{res['low']:.1f} to {res['high']:.1f} days")
    m3.metric("BMI", f"{bmi:.1f}", res["bmi_category"], delta_color="off")
    m4.metric("Age band", res["age_band"])

    rows = pd.DataFrame(res["breakdown"])
    fig = go.Figure(go.Bar(x=rows["Factor"], y=rows["Base"],
                           marker_color=[TEAL if e == "published" else AMBER if e == "direction only"
                                         else GREY for e in rows["Evidence"]],
                           text=[f"{v:+.1f}" for v in rows["Base"]], textposition="outside"))
    fig.update_layout(title="Where the expected stay comes from (days, base case)",
                      yaxis_title="Days", xaxis_title=None, height=340)
    st.plotly_chart(fig, width="stretch")
    st.caption("Bar colour: teal = published figure, amber = direction supported but size assumed, "
               "grey = assumption.")
    st.dataframe(rows, hide_index=True, width="stretch")

# ---------------------------------------------------------------- tab 2: scenario planner
with tab2:
    st.write("Estimate the bed days a unit's case mix needs. Shares are normalised, so they do not "
             "have to add up to 100.")
    s1, s2, s3 = st.columns([1, 1, 2])
    admissions = s1.number_input("Cath lab admissions per month", 10, 5000, 200, 10)
    stemi_pct = s1.slider("Primary PCI (STEMI), % of admissions", 0, 100, 25, 5)
    dm_pct = s1.slider("With diabetes, %", 0, 100, 40, 5)
    ch_pct = s1.slider("With prior cardiac history, %", 0, 100, 30, 5)
    s2.write("**Age mix**")
    age_mix = [s2.number_input(a, 0, 100, d, key=f"agemix_{a}") for a, d in zip(AGES, [50, 30, 20])]
    s3.write("**BMI mix** (illustrative defaults)")
    cols = s3.columns(len(TIER_NAMES))
    bmi_mix = [cols[i].number_input(TIER_NAMES[i], 0, 100, d, key=f"bmimix_{i}")
               for i, d in enumerate([3, 27, 33, 20, 11, 6])]
    if sum(age_mix) == 0 or sum(bmi_mix) == 0:
        st.error("Each mix needs at least one category above zero.")
    else:
        shares = {"procedure": {PROCS[0]: 1 - stemi_pct / 100, PROCS[1]: stemi_pct / 100},
                  "age": {a: v / sum(age_mix) for a, v in zip(AGES, age_mix)},
                  "bmi": {n: v / sum(bmi_mix) for n, v in zip(TIER_NAMES, bmi_mix)}}
        low, base, high = expected_los_for_mix(shares, dm_pct / 100, ch_pct / 100, A)
        proc_only = [sum(shares["procedure"][n] * getattr(A.procedures[n], k) for n in PROCS)
                     for k in ("low", "base", "high")]
        beds = [admissions * v / 30 for v in (low, base, high)]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Expected LOS per admission", f"{base:.2f} days", f"range {low:.2f} to {high:.2f}",
                  delta_color="off")
        k2.metric("Bed days per month", f"{admissions * base:,.0f}",
                  f"range {admissions * low:,.0f} to {admissions * high:,.0f}", delta_color="off")
        k3.metric("Average beds occupied", f"{beds[1]:.1f}", f"range {beds[0]:.1f} to {beds[2]:.1f}",
                  delta_color="off", help="Bed days divided by 30.")
        k4.metric("Extra bed days from age, diabetes, cardiac history, BMI",
                  f"{admissions * (base - proc_only[1]):,.0f}",
                  help="Bed days above what the procedure mix alone would need (base case).")
        fig = go.Figure(go.Bar(x=["Low", "Base", "High"], y=[admissions * v for v in (low, base, high)],
                               marker_color=[GREY, TEAL, GREY],
                               text=[f"{admissions * v:,.0f}" for v in (low, base, high)],
                               textposition="outside"))
        fig.update_layout(title="Bed days per month", yaxis_title="Bed days", height=320)
        st.plotly_chart(fig, width="stretch")
        st.caption("Uses averages across the mix and assumes the factors are independent.")

# ---------------------------------------------------------------- tab 3: upload
with tab3:
    st.write("Upload a CSV with columns `procedure`, `age`, `diabetes`, `cardiac_history`, `bmi`. "
             "Procedure must be `Elective PCI` or `Primary PCI (STEMI)`; diabetes and cardiac_history "
             "are 0/1 (or yes/no). **Use anonymised or simulated data only.**")
    template = pd.DataFrame({"procedure": ["Elective PCI", "Primary PCI (STEMI)", "Elective PCI"],
                             "age": [58, 71, 79], "diabetes": [0, 1, 1],
                             "cardiac_history": [0, 1, 0], "bmi": [26.1, 33.4, 24.0]})
    st.download_button("Download a template", template.to_csv(index=False), "cohort_template.csv", "text/csv")
    period = st.number_input("Period covered by the file (days)", 1, 365, 30, 1)
    up = st.file_uploader("Cohort CSV", type="csv")
    if up is not None:
        try:
            records, problems = parse_cohort(pd.read_csv(up))
            patients = [p for p, _ in records]
            if problems:
                st.warning(f"{len(problems)} row(s) skipped. First issues: " + " | ".join(problems[:5]))
            if patients:
                s = estimate_cohort(patients, A, period)
                u1, u2, u3, u4 = st.columns(4)
                u1.metric("Patients used", s["patients"])
                u2.metric("Bed days", f"{s['bed_days_base']:.0f}",
                          f"range {s['bed_days_low']:.0f} to {s['bed_days_high']:.0f}", delta_color="off")
                u3.metric("Mean LOS", f"{s['mean_los_base']:.2f} days")
                u4.metric("Average beds occupied", f"{s['beds_occupied_base']:.1f}",
                          f"range {s['beds_occupied_low']:.1f} to {s['beds_occupied_high']:.1f}",
                          delta_color="off")
                detail = pd.DataFrame([
                    {"procedure": p.procedure, "age": p.age, "bmi": p.bmi,
                     "expected_LOS_low": (r := estimate_los(p, A))["low"],
                     "expected_LOS_base": r["base"], "expected_LOS_high": r["high"]} for p in patients])
                by_proc = detail.groupby("procedure").agg(
                    Patients=("age", "size"), Mean_LOS_base=("expected_LOS_base", "mean"),
                    Bed_days_base=("expected_LOS_base", "sum")).round(2).reset_index()
                st.dataframe(by_proc, hide_index=True, width="stretch")
                st.dataframe(detail, hide_index=True, width="stretch")
                st.caption("These are the engine's estimates from the assumptions. To see how close they "
                           "are to real stays, use the next tab.")
        except Exception as exc:
            st.error(f"Could not read the file. Check the columns and values. ({exc})")

# ---------------------------------------------------------------- tab 4: check against actual stays
with tab4:
    st.write("Upload a cohort that includes the **actual length of stay** (column `actual_los`, in days) "
             "to see how close the engine is. This is a check, not a calibration: the assumptions are not "
             "changed. **Use anonymised or simulated data only.**")
    chk_template = template.assign(actual_los=[1, 4, 3])
    st.download_button("Download a template", chk_template.to_csv(index=False),
                       "actual_stays_template.csv", "text/csv", key="dl_actual")
    up2 = st.file_uploader("Cohort CSV with actual_los", type="csv", key="up_actual")
    if up2 is not None:
        try:
            records, problems = parse_cohort(pd.read_csv(up2), need_actual=True)
            if problems:
                st.warning(f"{len(problems)} row(s) skipped. First issues: " + " | ".join(problems[:5]))
            if records:
                out = compare_with_actual(records, A)
                if out["patients"] < 30:
                    st.warning(f"Only {out['patients']} patients. With fewer than 30, treat these figures "
                               "as a rough guide.")
                k1, k2, k3 = st.columns(3)
                k1.metric("Patients compared", out["patients"])
                k2.metric("Mean actual LOS", f"{out['mean_actual']:.2f} days")
                k3.metric("Mean engine estimate", f"{out['mean_predicted']:.2f} days")
                k4, k5, k6 = st.columns(3)
                k4.metric("Bias (estimate minus actual)", f"{out['bias']:+.2f} days",
                          "engine overestimates" if out["bias"] > 0 else
                          "engine underestimates" if out["bias"] < 0 else "no bias",
                          delta_color="off")
                k5.metric("Average error (MAE)", f"{out['mae']:.2f} days",
                          help="Average size of the gap between estimate and actual, in days.")
                k6.metric("Actual stays inside the range", f"{out['coverage_pct']:.0f}%",
                          help="Share of patients whose actual stay fell between the engine's low and high "
                               "values. It is not a statistical confidence level.")
                res = pd.DataFrame(out["rows"])
                fig = go.Figure()
                for inside, colour, label in [(True, TEAL, "Inside range"), (False, AMBER, "Outside range")]:
                    d = res[res["within_range"] == inside]
                    if len(d):
                        fig.add_trace(go.Scatter(
                            x=d["actual"], y=d["base"], mode="markers", name=label, marker=dict(color=colour),
                            error_y=dict(type="data", symmetric=False, array=d["high"] - d["base"],
                                         arrayminus=d["base"] - d["low"], color=colour, thickness=1)))
                top = max(res["actual"].max(), res["high"].max()) + 0.5
                fig.add_trace(go.Scatter(x=[0, top], y=[0, top], mode="lines", name="Perfect match",
                                         line=dict(color=GREY, dash="dot")))
                fig.update_layout(title="Engine estimate against actual stay (bars show the low to high range)",
                                  xaxis_title="Actual LOS (days)", yaxis_title="Engine estimate (days)", height=380)
                st.plotly_chart(fig, width="stretch")
                by_proc = res.groupby("procedure").agg(
                    Patients=("actual", "size"), Mean_actual=("actual", "mean"), Mean_estimate=("base", "mean"),
                    Bias=("error", "mean"), MAE=("error", lambda e: e.abs().mean()),
                    Inside_range_pct=("within_range", lambda w: 100 * w.mean())).round(2).reset_index()
                st.dataframe(by_proc, hide_index=True, width="stretch")
                st.caption("Positive bias means the engine estimates longer stays than actually happened. A "
                           "very high share inside the range can simply mean the range is wide. If the figures "
                           "are far off, replace the base values in the sidebar with your unit's numbers.")
        except Exception as exc:
            st.error(f"Could not read the file. Check the columns and values. ({exc})")

# ---------------------------------------------------------------- tab 5: evidence
with tab5:
    st.subheader("How the calculation works")
    st.markdown("**Expected LOS = baseline for the procedure + age + diabetes + cardiac history + BMI**, "
                "floored at zero. Each term has a low, base and high value, so the result is a range.")
    table = [{"Term": f"Baseline: {n}", "Low": p.low, "Base": p.base, "High": p.high,
              "Evidence": p.evidence, "Source or note": p.source} for n, p in PROCEDURES.items()]
    table += [{"Term": f"Age: {n}", "Low": p.low, "Base": p.base, "High": p.high,
               "Evidence": p.evidence, "Source or note": p.source} for n, p in AGE_BANDS.items()]
    table += [{"Term": "Diabetes", "Low": DIABETES.low, "Base": DIABETES.base, "High": DIABETES.high,
               "Evidence": DIABETES.evidence, "Source or note": DIABETES.source},
              {"Term": "Prior cardiac history", "Low": CARDIAC_HISTORY.low, "Base": CARDIAC_HISTORY.base,
               "High": CARDIAC_HISTORY.high, "Evidence": CARDIAC_HISTORY.evidence,
               "Source or note": CARDIAC_HISTORY.source},
              {"Term": "BMI: Overweight or obese (CTO-registry preset)", "Low": BMI_PRESETS[CTO_REGISTRY]["Overweight"].low,
               "Base": BMI_PRESETS[CTO_REGISTRY]["Overweight"].base,
               "High": BMI_PRESETS[CTO_REGISTRY]["Overweight"].high,
               "Evidence": BMI_PRESETS[CTO_REGISTRY]["Overweight"].evidence, "Source or note": BMI_PRESETS[CTO_REGISTRY]["Overweight"].source}]
    st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    st.markdown(
        "**About BMI.** A large CTO-PCI registry (PROGRESS-CTO) reported slightly shorter stays at higher "
        "BMI (the obesity paradox). That is one registry of complex elective cases, so the default "
        "applies no BMI effect and the registry pattern is an optional extrapolation. The project's "
        "original tier assumptions are kept as a what-if option only.\n\n"
        "**Limits.** Evidence is mostly US and registry data, so it may not match your hospital. "
        "Studies support the direction of the age, diabetes and cardiac-history effects but not "
        "their size in days. The tool is not calibrated on real stays: to use it for real planning, "
        "use the \"Check against actual stays\" tab to compare its estimates with your own LOS data.")
