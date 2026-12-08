# CardioMetabolic LOS Engine

**Live dashboard:** [Open the interactive planner](https://cardiometabolic-los-engine-2j65k5attv9hmqj22xofdw.streamlit.app/)  
**Slides:** [CardioMetabolic_LOS_Engine.pptx](CardioMetabolic_LOS_Engine.pptx)

> **Please read first:** This is a **portfolio and learning project**, not a validated clinical tool and not medical advice. Only some length-of-stay (LOS) values come from published data. Every number is labelled **published**, **direction only** or **assumption**, so you can see how well it is supported. Replace the assumptions with your own unit's LOS data before using the logic for real planning.

## The problem
Cath lab and bed managers need to estimate how many bed days a mix of patients will use. A single average hides the uncertainty and hides which inputs are solid and which are guesses. This tool gives an expected LOS as a **range** (low, base, high), shows where each number comes from, and lets you change the assumptions.

## What it does
1. Calculates BMI and classifies it with the [WHO adult categories](https://www.who.int/news-room/fact-sheets/detail/obesity-and-overweight).
2. Estimates LOS for one patient from procedure type, age band, diabetes, prior cardiac history and BMI.
3. Adds up a group of patients (or a case mix) into total bed days and the average number of beds occupied.
4. Lets you edit every assumption and compare three BMI presets.
5. Checks the estimates against actual stays from your own anonymised data: bias, average error and the share of stays that fall inside the range.

**LOS = baseline for the procedure + age + diabetes + cardiac history + BMI**, floored at zero days. Each term has a low, base and high value.

## Evidence labels
| Label | Meaning |
|---|---|
| published | A published figure is used and the source is named in the code and the dashboard |
| direction only | Studies support the direction of the effect, but the size in days is an assumption |
| assumption | No published figure was used; replace it with your unit's data |

## A finding worth noting: BMI
The first version of this project assumed that higher BMI means a longer stay. The registry evidence found in this work points the other way (an "obesity paradox" in observational data), so the default BMI setting applies **no BMI effect**. The sidebar offers three presets:
- **Neutral (no BMI effect):** default.
- **CTO-PCI registry pattern (extrapolated):** about 0.3 days shorter for BMI 25 or more. It comes from one registry of complex elective cases (PROGRESS-CTO, 8,401 patients: mean stay 1.5 against 1.8 days) and is applied here to all PCI, including STEMI. Labelled **direction only**, because the study does not cover that use and the size in days is assumed.
- **Original tier assumptions:** the project's first guesses, kept as a what-if only and flagged in the dashboard as not evidence-based.

## Example output
```text
Patient: Primary PCI (STEMI), age 71, diabetes, prior cardiac history, BMI 33.4
Expected LOS: 4.4 days (range 2.5 to 5.9)
  Baseline: Primary PCI (STEMI)    +3.6  [published]
  Age: 65 to 74                    +0.2  [direction only]
  BMI: Obesity Class I             +0.0  [assumption]
  Diabetes                         +0.3  [direction only]
  Prior cardiac history            +0.3  [direction only]

Cohort of 6 patients: 16.2 bed days (range 9.2 to 23.4), mean LOS 2.7 days
```

## Interactive dashboard
`app.py` is a Streamlit dashboard built on the same engine. It has five tabs:
- **Patient calculator:** enter procedure, age, diabetes, cardiac history, weight and height to see the expected LOS, its range, and a bar chart of each factor coloured by evidence level.
- **Scenario planner:** enter monthly admissions and a case mix to estimate bed days and the average number of beds occupied.
- **Upload a cohort:** upload a CSV (a template can be downloaded in the app). Use anonymised or simulated data only.
- **Check against actual stays:** upload a CSV that includes `actual_los` (days) to see the engine's bias, average error (MAE) and how many actual stays fall inside its range. This is a check, not a calibration: nothing is refitted.
- **Evidence and method:** the sources behind each number and how the calculation works.

Run it locally:
```bash
pip install -r requirements.txt
streamlit run app.py
```

## How to run the engine and the tests
```bash
git clone https://github.com/yosras-dotcomAi/CardioMetabolic-LOS-Engine.git
cd CardioMetabolic-LOS-Engine
python los_engine.py
pip install pytest
pytest
```
The test suite has 78 tests, including every BMI tier boundary and age band edge, the comparison with actual stays and the CSV reader.

## Files
| File | Purpose |
|---|---|
| `los_engine.py` | The calculation engine and all assumptions in one place |
| `app.py` | Streamlit dashboard |
| `cohort_io.py` | Reads cohort CSV files and reports bad rows clearly |
| `test_engine.py` | Unit tests for the engine |
| `test_cohort_io.py` | Unit tests for the CSV reader |
| `requirements.txt` | Dependencies |
| `CardioMetabolic_LOS_Engine.pptx` | Project slides (7 slides) |

## Quality notes
- **Tier and age boundaries have no gaps.** Each band includes its lower limit and excludes its upper limit, and the tests check this.
- **Inputs are validated:** impossible weights, heights and ages raise a clear error.
- **No real hospital or patient data** is used anywhere. The demo values are invented.

## Limitations
- Only some values are published figures. Most effect sizes in days are assumptions.
- The BMI evidence is observational and comes from CTO-PCI patients, so it does not prove cause and is extrapolated to other PCI.
- The tool is not fitted to real outcomes. The "Check against actual stays" tab lets a unit test it on its own anonymised data, but no such check has been run in this repository.
- Factors are treated as independent when estimating a case mix.

## Possible next step
Fit the terms to real (approved, anonymised) LOS data from a unit, then compare the engine's estimate with actual bed days.

## Author
**Yosra El Nagar**, Cath Lab Head Nurse moving into Healthcare Data Analytics
[LinkedIn](https://www.linkedin.com/in/yosra-nagar-9a6862118/) | [GitHub](https://github.com/yosras-dotcomAi)
