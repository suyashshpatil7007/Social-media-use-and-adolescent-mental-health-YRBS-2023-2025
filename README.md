# Social media use and adolescent mental health, YRBS 2023–2025

Analysis code for the paper:

> Patil SS. *Adolescent Mental Health Improved, but the Social Media Gap Persisted: Frequent Social Media Use, Cyberbullying and Suicidal Ideation in U.S. High School Students, YRBS 2023–2025.* [Journal, year — add after acceptance]

Author: Suyash S. Patil, Department of Computer Science and Engineering, Rajarambapu Institute of Technology, India · ORCID [0009-0004-9528-6618](https://orcid.org/0009-0004-9528-6618)

## Data

The study uses the public-use national high school files of the CDC Youth Risk Behavior Survey (YRBS), 2023 and 2025. The data are not included here; download them free from CDC: https://www.cdc.gov/yrbs/data/index.html

Files needed for each year (put them in a folder or a Kaggle dataset):

- `XXH2023_YRBS_Data.dat`, `2023XXH-SAS-Input-Program.sas`, `2023XXH-Formats-Program.sas`
- `XXH2025_YRBS_Data.dat`, `2025XXH-SAS-Input-Program.sas`, `2025XXH-Formats-Program.sas`

## Scripts (run in this order, in one Kaggle or Colab notebook)

| Script | What it does | Output (in `yrbs_data/results/`) |
| --- | --- | --- |
| `yrbs_all_in_one.py` | Reads the CDC files, converts them to CSV, matches variables across years, and runs the main analysis | `variable_map.csv`, Tables 1–4 (prevalence, prevalence ratios by year, mediation, mediators) |
| `yrbs_part3.py` | Prevalence by year and exposure group, Figure 1, multiple imputation, and an R cross-check | `table5_prev_by_group.csv`, `figure1_prev_by_group.png/.pdf`, `table6_mi_sensitivity.csv`, `r_survey_check.R` |
| `yrbs_part4_demographics.py` | Sex, grade and race/ethnicity rows for Table 1 | `table1_demographics.csv` |
| `yrbs_part5_subgroups.py` | Results by sex and sexual identity; interaction on the additive scale (adjusted difference-in-differences and RERI) | `table7_subgroups.csv`, `table8_additive.csv` |
| `r_survey_check.R` | Re-estimates the main models with R's `survey` package | printed results |

Each part after the first must run in the same notebook session as `yrbs_all_in_one.py`.

## Methods in brief

- Exposure: social media use about once an hour or more.
- Outcomes: persistent sadness or hopelessness; seriously considered, planned and attempted suicide.
- Modified Poisson regression (log link) with design-based (Taylor linearisation) variance using the YRBS weights, strata and PSUs; strata nested within year.
- Change between years tested with an exposure × year product term (ratio of prevalence ratios) and on the additive scale.
- Race and ethnicity were asked differently in 2025, so the models use year-specific categories.

## Requirements

Python 3 with `pandas`, `numpy`, `statsmodels`, `scipy`, `matplotlib`, `requests`; R with the `survey` package (installed automatically on Kaggle).

## License

Code: MIT License. YRBS data: U.S. CDC, public domain.
