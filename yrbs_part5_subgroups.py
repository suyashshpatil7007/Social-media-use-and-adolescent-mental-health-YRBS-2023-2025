"""
YRBS PART 5 - subgroup and additive-scale analyses.
Run in a NEW CELL in the same Kaggle notebook after yrbs_all_in_one.py
(if the session restarted, run the all-in-one cell first). About 2-5 minutes.

Adds:
  table7_subgroups.csv   aPRs for hourly social media use by year, and their ratio,
                         separately for girls / boys and for heterosexual / LGBQ+
                         students, plus a test of whether the change differs by group
  table8_additive.csv    interaction on the ADDITIVE scale: adjusted difference-in-
                         differences (percentage points) and RERI with 95% CIs
"""
import os
import numpy as np
import pandas as pd
from scipy import stats

if "build_year" not in globals():
    raise SystemExit("Run the yrbs_all_in_one.py cell first (same notebook session).")

# Sexual identity: Q64 in 2023, Q62 in 2025 (CDC Data User's Guides). Same answers:
# 1 Heterosexual, 2 Gay or lesbian, 3 Bisexual, 4 Some other way, 5 Questioning,
# 6 Do not know what the question is asking (set to missing).
SEXID_Q = {2023: "Q64", 2025: "Q62"}
OUTCOMES = ["consider_suic", "sad", "plan_suic", "attempt_suic"]

parts = []
for y in (2023, 2025):
    d, _ = build_year(y)
    raw = pd.read_csv(os.path.join(BASE, f"yrbs_{y}.csv"), usecols=[SEXID_Q[y]], low_memory=False)
    s = to_num(raw[SEXID_Q[y]])
    d["lgbq"] = np.where(s.isin([1]), 0.0, np.where(s.isin([2, 3, 4, 5]), 1.0, np.nan))
    parts.append(d)
data = pd.concat(parts, ignore_index=True)
data["y2025"] = (data["year"] == 2025).astype(float)
OUTCOMES = [o for o in OUTCOMES if o in data.columns]

# Year-specific race categories would together duplicate the year term. Give both
# years a common reference group (each year's largest category) so the year
# coefficient is identified (needed for RERI). Other estimates are unchanged.
for y in (2023, 2025):
    m = data.year == y
    top = data.loc[m, "raceeth"].value_counts().idxmax()
    data.loc[m & (data["raceeth"] == top), "raceeth"] = "ref"
COVARS_R = "C(raceeth, Treatment('ref'))"

print("\nLGBQ+ (weighted %):",
      {y: round(wprev(data[data.year == y], "lgbq")[0], 1) for y in (2023, 2025)})


def fmt(t):
    return f"{t[0]:.2f} ({t[1]:.2f}\u2013{t[2]:.2f})"


# ================= Table 7: subgroups =================
rows = []
groups = [("Sex", "female", {1.0: "Girls", 0.0: "Boys"}, "C(grade) + " + COVARS_R),
          ("Sexual identity", "lgbq", {0.0: "Heterosexual", 1.0: "LGBQ+"},
           "female + C(grade) + " + COVARS_R)]
for gname, gvar, labels, covs in groups:
    for o in OUTCOMES:
        base = data.dropna(subset=[o, "sm_hourly", gvar, "female", "grade", "raceeth", "weight"])
        for val, lab in labels.items():
            d = base[base[gvar] == val]
            res = fit_pr(f"{o} ~ sm_hourly * y2025 + {covs}", d)
            p23 = lincom(res, ["sm_hourly"])
            p25 = lincom(res, ["sm_hourly", "sm_hourly:y2025"])
            rat = lincom(res, ["sm_hourly:y2025"])
            rows.append({"subgroup": gname, "group": lab, "outcome": o, "n": len(d),
                         "aPR_2023": fmt(p23), "aPR_2025": fmt(p25), "ratio": fmt(rat),
                         "p_change": round(res.pvalues["sm_hourly:y2025"], 4),
                         "p_group_differs": ""})
        # does the 2023->2025 change differ between the two groups? (3-way term)
        res3 = fit_pr(f"{o} ~ sm_hourly * y2025 * {gvar} + {covs}", base)
        k = f"sm_hourly:y2025:{gvar}"
        rows[-1]["p_group_differs"] = round(res3.pvalues[k], 4)
t7 = pd.DataFrame(rows)
t7.to_csv(os.path.join(RES, "table7_subgroups.csv"), index=False)
print("\nTable 7 - hourly social media aPRs by subgroup")
print(t7.to_string(index=False))


# ================= Table 8: additive scale =================
def fit_lpm_cov(formula, d):
    import patsy
    yv, X = patsy.dmatrices(formula, d, return_type="dataframe")
    dd = d.loc[yv.index]
    w = dd["weight"].values
    Xv, y_ = X.values, yv.values.ravel()
    B = (Xv * w[:, None]).T @ Xv
    Binv = np.linalg.pinv(B)
    beta = Binv @ (Xv * w[:, None]).T @ y_
    U = Xv * (w * (y_ - Xv @ beta))[:, None]
    cov = Binv @ design_meat(U, dd) @ Binv
    return pd.Series(beta, index=X.columns), pd.DataFrame(cov, index=X.columns, columns=X.columns)


rows = []
for o in OUTCOMES:
    d = data.dropna(subset=[o, "sm_hourly", "female", "grade", "raceeth", "weight"]).copy()
    # (a) adjusted difference-in-differences, percentage points
    b, V = fit_lpm_cov(f"{o} ~ sm_hourly * y2025 + female + C(grade) + " + COVARS_R, d)
    k = "sm_hourly:y2025"
    did, se = 100 * b[k], 100 * np.sqrt(V.loc[k, k])
    # (b) RERI. Reference = lowest-risk cell (2025, less than hourly), so both
    # factors are risk factors: hourly use, and being surveyed in 2023.
    d["y2023"] = 1.0 - d["y2025"]
    res = fit_pr(f"{o} ~ sm_hourly * y2023 + female + C(grade) + " + COVARS_R, d)
    ba, bb, bab = (res.params["sm_hourly"], res.params["y2023"], res.params["sm_hourly:y2023"])
    rr10, rr01, rr11 = np.exp(ba), np.exp(bb), np.exp(ba + bb + bab)
    reri = rr11 - rr10 - rr01 + 1
    g = np.array([rr11 - rr10, rr11 - rr01, rr11])
    Cm = res.cov_params().loc[["sm_hourly", "y2023", "sm_hourly:y2023"],
                             ["sm_hourly", "y2023", "sm_hourly:y2023"]].values
    se_r = float(np.sqrt(g @ Cm @ g))
    rows.append({"outcome": o, "n": len(d),
                 "adj_DiD_pp (2025 minus 2023 gap)": f"{did:.1f} ({did - 1.96 * se:.1f} to {did + 1.96 * se:.1f})",
                 "p_DiD": round(2 * stats.norm.sf(abs(did / se)), 4),
                 "RERI": f"{reri:.2f} ({reri - 1.96 * se_r:.2f} to {reri + 1.96 * se_r:.2f})",
                 "p_RERI": round(2 * stats.norm.sf(abs(reri / se_r)), 4)})
t8 = pd.DataFrame(rows)
t8.to_csv(os.path.join(RES, "table8_additive.csv"), index=False)
print("\nTable 8 - interaction on the additive scale")
print("  adj_DiD > 0: the hourly-use gap in prevalence was LARGER in 2025 than in 2023 (pp).")
print("  RERI (reference = 2025, less than hourly): > 0 means the hourly-use excess risk")
print("  was larger in 2023 than in 2025; 0 = no additive interaction.")
print(t8.to_string(index=False))
print("\nSaved table7_subgroups.csv and table8_additive.csv in", RES)
print("Copy everything from 'LGBQ+' down and paste it to Claude.")
