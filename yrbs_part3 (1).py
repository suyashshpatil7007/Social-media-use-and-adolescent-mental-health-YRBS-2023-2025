"""
YRBS PART 3 - run in a NEW CELL, after yrbs_all_in_one.py has finished in the
same notebook session (it reuses the functions and data defined there).
If the session was restarted, run the all-in-one cell again first.

Adds:
  table5_prev_by_group.csv     prevalence of each outcome by year x social media
                               group, change 2023->2025 within each group, and the
                               difference-in-differences (percentage points) with
                               design-based 95% CI
  figure1_prev_by_group.png/.pdf   Figure 1 for the paper (300 dpi)
  table6_mi_sensitivity.csv    Table 2 re-estimated after multiple imputation
                               (MICE, 20 imputations, Rubin's rules)
  analysis_data.csv +
  r_survey_check.R             the same main models in R's `survey` package
"""

import os
import shutil
import subprocess
import numpy as np
import pandas as pd

if "build_year" not in globals():
    raise SystemExit("Run the yrbs_all_in_one.py cell first (same notebook session).")

N_IMPUTATIONS = 20
OUTCOME_LABELS = {"sad": "Persistent sadness\nor hopelessness",
                  "consider_suic": "Seriously considered\nsuicide",
                  "plan_suic": "Made a suicide\nplan",
                  "attempt_suic": "Attempted\nsuicide"}

# ---------- rebuild the harmonised data (fast) ----------
parts = [build_year(y)[0] for y in (2023, 2025)]
data = pd.concat(parts, ignore_index=True)
data["y2025"] = (data["year"] == 2025).astype(float)
outcomes = [o for o in OUTCOME_LABELS if o in data.columns]


# ---------- weighted linear probability model, design-based SE ----------
def fit_lpm(formula, d):
    import patsy
    y, X = patsy.dmatrices(formula, d, return_type="dataframe")
    dd = d.loc[y.index]
    w = dd["weight"].values
    Xv, yv = X.values, y.values.ravel()
    B = (Xv * w[:, None]).T @ Xv
    Binv = np.linalg.pinv(B)
    beta = Binv @ (Xv * w[:, None]).T @ yv
    U = Xv * (w * (yv - Xv @ beta))[:, None]
    cov = Binv @ design_meat(U, dd) @ Binv
    return pd.Series(beta, index=X.columns), pd.DataFrame(cov, index=X.columns, columns=X.columns)


# ================= Table 5 + Figure 1 =================
rows = []
for o in outcomes:
    for g, gname in [(0.0, "Less than hourly"), (1.0, "Hourly or more")]:
        r = {"outcome": o, "group": gname}
        for y in (2023, 2025):
            p, lo, hi, n = wprev(data[(data.year == y) & (data.sm_hourly == g)], o)
            r.update({f"pct_{y}": round(p, 1), f"lo_{y}": round(lo, 1),
                      f"hi_{y}": round(hi, 1), f"n_{y}": n})
        d = data[(data.sm_hourly == g)].dropna(subset=[o, "weight"])
        b, V = fit_lpm(f"{o} ~ y2025", d)
        ch, se = 100 * b["y2025"], 100 * np.sqrt(V.loc["y2025", "y2025"])
        r.update({"change_pp": round(ch, 1), "change_lo": round(ch - 1.96 * se, 1),
                  "change_hi": round(ch + 1.96 * se, 1)})
        rows.append(r)
    # difference-in-differences: did the hourly group improve less?
    d = data.dropna(subset=[o, "sm_hourly", "weight"])
    b, V = fit_lpm(f"{o} ~ sm_hourly * y2025", d)
    k = "sm_hourly:y2025"
    did, se = 100 * b[k], 100 * np.sqrt(V.loc[k, k])
    from scipy import stats
    rows.append({"outcome": o, "group": "DiD (hourly - less)",
                 "change_pp": round(did, 1), "change_lo": round(did - 1.96 * se, 1),
                 "change_hi": round(did + 1.96 * se, 1),
                 "p_did": round(2 * stats.norm.sf(abs(did / se)), 4)})
t5 = pd.DataFrame(rows)
t5.to_csv(os.path.join(RES, "table5_prev_by_group.csv"), index=False)
print("\nTable 5 - prevalence by year and social media group (%), change in percentage points")
print(t5.to_string(index=False))

# ---------- Figure 1 ----------
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

C_LESS, C_HOUR = "#257de0", "#f47230"       # validated categorical slots 1-2
INK, INK2, GRID = "#1f1f1f", "#666666", "#e7e7e7"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                     "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2})

fig, axes = plt.subplots(1, len(outcomes), figsize=(2.6 * len(outcomes), 3.4), dpi=300)
axes = np.atleast_1d(axes)
for ax, o in zip(axes, outcomes):
    sub = t5[t5.outcome == o]
    ymax = max(sub[["hi_2023", "hi_2025"]].max())
    # push labels apart when the two groups are close at the same year
    vals = {g: (sub[sub.group == g].iloc[0]["pct_2023"], sub[sub.group == g].iloc[0]["pct_2025"])
            for g in ["Less than hourly", "Hourly or more"]}
    nudge = {g: [0, 0] for g in vals}
    for i in (0, 1):
        a, b = vals["Less than hourly"][i], vals["Hourly or more"][i]
        if abs(a - b) < 0.08 * ymax * 1.15:
            hi_g = "Less than hourly" if a >= b else "Hourly or more"
            lo_g = "Hourly or more" if hi_g == "Less than hourly" else "Less than hourly"
            nudge[hi_g][i], nudge[lo_g][i] = 6, -6
    for gname, col, mk in [("Less than hourly", C_LESS, "o"), ("Hourly or more", C_HOUR, "s")]:
        r = sub[sub.group == gname].iloc[0]
        xs = [0, 1]
        ps = [r["pct_2023"], r["pct_2025"]]
        err = [[r["pct_2023"] - r["lo_2023"], r["pct_2025"] - r["lo_2025"]],
               [r["hi_2023"] - r["pct_2023"], r["hi_2025"] - r["pct_2025"]]]
        ax.errorbar(xs, ps, yerr=err, color=col, marker=mk, markersize=6, lw=2,
                    capsize=3, elinewidth=1, label=gname, zorder=3)
        ax.annotate(f"{ps[1]:.1f}%", (1, ps[1]), xytext=(7, nudge[gname][1]),
                    textcoords="offset points", va="center", fontsize=8, color=INK)
        ax.annotate(f"{ps[0]:.1f}%", (0, ps[0]), xytext=(-7, nudge[gname][0]),
                    textcoords="offset points", va="center", ha="right", fontsize=8, color=INK)
    ax.set_xlim(-0.45, 1.45)
    ax.set_xticks([0, 1], ["2023", "2025"])
    ax.set_ylim(0, ymax * 1.15)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    ax.set_title(OUTCOME_LABELS[o], fontsize=9, color=INK)
axes[0].set_ylabel("Weighted prevalence (95% CI)")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, ["Social media less than hourly", "Social media hourly or more"],
           loc="lower center", ncol=2, frameon=False, fontsize=9,
           bbox_to_anchor=(0.5, -0.02))
fig.tight_layout(rect=(0, 0.07, 1, 1))
for ext in ("png", "pdf"):
    fig.savefig(os.path.join(RES, f"figure1_prev_by_group.{ext}"), bbox_inches="tight")
plt.close(fig)
print("\nFigure 1 saved:", os.path.join(RES, "figure1_prev_by_group.png"))


# ================= Table 6: multiple imputation sensitivity =================
from statsmodels.imputation.mice import MICEData

imp_cols = ["sm_hourly", "short_sleep", "ebully", "female", "grade", "race_code",
            "y2025"] + outcomes
work = data.copy()
work["race_code"] = pd.factorize(work["raceeth"])[0].astype(float)
work.loc[work["raceeth"].isna(), "race_code"] = np.nan
work = work.dropna(subset=["weight"]).reset_index(drop=True)
mdata = MICEData(work[imp_cols].copy())          # predictive mean matching
print(f"\nMultiple imputation: {N_IMPUTATIONS} datasets "
      f"(missing values imputed: {int(work[imp_cols].isna().sum().sum()):,})")
mdata.update_all(10)                             # burn-in
estimates = {o: [] for o in outcomes}
for m in range(N_IMPUTATIONS):
    mdata.update_all(3)
    d = work[["year", "stratum", "psu", "weight"]].copy()
    for c in imp_cols:
        d[c] = mdata.data[c].values
    d["raceeth"] = d["race_code"].round().astype(int).astype(str)
    d["grade"] = d["grade"].round().clip(1, 4)
    for o in outcomes:
        res = fit_pr(f"{o} ~ sm_hourly * y2025 + {COVARS}", d)
        e23 = lincom(res, ["sm_hourly"])
        e25 = lincom(res, ["sm_hourly", "sm_hourly:y2025"])
        ei = lincom(res, ["sm_hourly:y2025"])
        estimates[o].append([(e23[3], e23[4]), (e25[3], e25[4]), (ei[3], ei[4])])
    print(f"  imputation {m + 1}/{N_IMPUTATIONS} done")


def rubin(pairs):
    q = np.array([p[0] for p in pairs])
    u = np.array([p[1] ** 2 for p in pairs])
    m = len(q)
    qbar, ubar, b = q.mean(), u.mean(), q.var(ddof=1)
    t = ubar + (1 + 1 / m) * b
    return qbar, np.sqrt(t)


from scipy import stats
rows = []
for o in outcomes:
    out = [o, N_IMPUTATIONS]
    for j in range(3):
        q, se = rubin([e[j] for e in estimates[o]])
        out += [round(np.exp(q), 2), round(np.exp(q - 1.96 * se), 2), round(np.exp(q + 1.96 * se), 2)]
        if j == 2:
            out.append(round(2 * stats.norm.sf(abs(q / se)), 4))
    rows.append(out)
t6 = pd.DataFrame(rows, columns=["outcome", "imputations",
                                 "PR_2023", "lo_2023", "hi_2023",
                                 "PR_2025", "lo_2025", "hi_2025",
                                 "ratio_2025_vs_2023", "ratio_lo", "ratio_hi", "p_interaction"])
t6.to_csv(os.path.join(RES, "table6_mi_sensitivity.csv"), index=False)
print("\nTable 6 - hourly social media PRs after multiple imputation")
print(t6.to_string(index=False))


# ================= R survey-package check =================
cols = ["year", "y2025", "stratum", "psu", "weight", "sm_hourly", "female", "grade",
        "raceeth", "short_sleep", "ebully"] + outcomes
data[cols].to_csv(os.path.join(RES, "analysis_data.csv"), index=False)
r_code = r'''# Cross-check of Table 2 with the R survey package
# install.packages("survey")   # first time only
library(survey)
options(survey.lonely.psu = "certainty")   # same handling as the Python script
d <- read.csv("analysis_data.csv")
d$grade   <- factor(d$grade)
d$raceeth <- factor(d$raceeth)
d$strat_y <- paste(d$year, d$stratum)
d$psu_y   <- paste(d$year, d$stratum, d$psu)
des <- svydesign(ids = ~psu_y, strata = ~strat_y, weights = ~weight,
                 nest = TRUE, data = d)
for (o in c(OUTCOMES)) {
  f  <- as.formula(paste(o, "~ sm_hourly * y2025 + female + grade + raceeth"))
  ok <- complete.cases(d[, c(o, "sm_hourly", "female", "grade", "raceeth")])
  m  <- svyglm(f, design = subset(des, ok), family = quasipoisson(link = "log"))
  pr23 <- svycontrast(m, c("sm_hourly" = 1))
  pr25 <- svycontrast(m, c("sm_hourly" = 1, "sm_hourly:y2025" = 1))
  int  <- svycontrast(m, c("sm_hourly:y2025" = 1))
  show <- function(x) sprintf("%.2f (%.2f-%.2f)", exp(coef(x)),
                              exp(coef(x) - 1.96 * SE(x)), exp(coef(x) + 1.96 * SE(x)))
  p <- 2 * pnorm(-abs(coef(int) / SE(int)))
  cat(sprintf("%-14s PR2023 %s | PR2025 %s | ratio %s | p=%.4f\n",
              o, show(pr23), show(pr25), show(int), p))
}
'''.replace("c(OUTCOMES)", "c(" + ", ".join(f'"{o}"' for o in outcomes) + ")")
r_path = os.path.join(RES, "r_survey_check.R")
open(r_path, "w").write(r_code)

if shutil.which("Rscript"):
    print("\nRunning the R check ...")
    subprocess.run('Rscript -e \'if (!requireNamespace("survey", quietly=TRUE)) '
                   'install.packages("survey", repos="https://cloud.r-project.org")\'',
                   shell=True)
    subprocess.run(f'cd "{RES}" && Rscript r_survey_check.R', shell=True)
    print("Compare these lines with Table 2: they should agree to about 2 decimals.")
else:
    print("\nR is not installed here. r_survey_check.R and analysis_data.csv are in", RES)
    print("Run them in RStudio or a Colab R notebook and compare with Table 2.")

if IN_KAGGLE and shutil.which("rclone"):
    run(f'rclone copy "{BASE}" "{RCLONE_REMOTE}:{DRIVE_FOLDER}"')
print("\nPart 3 finished. New files are in", RES)
