"""
YRBS PART 4 - demographic rows for Table 1.
Run in a NEW CELL in the same Kaggle notebook, after yrbs_all_in_one.py
(and Part 3, if you like). If the session restarted, run the all-in-one cell first.

Output: results/table1_demographics.csv, and the rows printed as a markdown table.
"""
import os
import numpy as np
import pandas as pd

if "build_year" not in globals():
    raise SystemExit("Run the yrbs_all_in_one.py cell first (same notebook session).")

import re
import glob


def race_labels(year):
    """Read the raceeth value labels from that year's SAS formats program.
    The race/ethnicity question changed in 2025, so codes differ between years."""
    best = {}
    for p in glob.glob(os.path.join(BASE, "raw", str(year), "*.sas")):
        txt = re.sub(r"/\*.*?\*/", " ", open(p, encoding="latin-1").read(), flags=re.S)
        for name, body in re.findall(r"\bvalue\s+(\$?\w+)\s+(.*?);", txt, flags=re.I | re.S):
            pairs = re.findall(r"(?<![\w'\"])'?(\d+)'?\s*=\s*[\"']([^\"']+)[\"']", body)
            labs = " ".join(l.lower() for _, l in pairs)
            if pairs and "white" in labs and "multiple" in labs:
                cand = {int(k): v.strip() for k, v in pairs}
                if "race" in name.lower() or len(cand) > len(best):
                    best = cand
    return best


parts = [build_year(y)[0] for y in (2023, 2025)]
data = pd.concat(parts, ignore_index=True)
data["race_num"] = pd.to_numeric(data["raceeth"].astype(str).str.split("_").str[-1],
                                 errors="coerce")
# Used when the SAS formats file has no readable raceeth labels.
# 2023: CDC's usual coding (race and Hispanic ethnicity asked separately).
# 2025: combined race/ethnicity question, codes in answer order A-G, then multiple.
# Confirm against the formats programs / Data User's Guides before publishing.
FALLBACK_RACE = {
    2023: {1: "American Indian or Alaska Native", 2: "Asian", 3: "Black or African American",
           4: "Native Hawaiian or Other Pacific Islander", 5: "White", 6: "Hispanic or Latino",
           7: "Multiple races, Hispanic", 8: "Multiple races, non-Hispanic"},
    2025: {1: "American Indian or Alaska Native", 2: "Asian", 3: "Black or African American",
           4: "Hispanic or Latino", 5: "Middle Eastern or North African",
           6: "Native Hawaiian or Other Pacific Islander", 7: "White",
           8: "Multiple races, Hispanic", 9: "Multiple races, non-Hispanic"},
}
LABELS = {y: (race_labels(y) or FALLBACK_RACE[y]) for y in (2023, 2025)}
for y in (2023, 2025):
    print(f"\nraceeth codes in {y} (label from SAS formats file):")
    counts = data[data.year == y]["race_num"].value_counts().sort_index()
    for code, n in counts.items():
        print(f"  {int(code)} = {LABELS[y].get(int(code), '(no label found)')}   n={n:,}")

rows = []


def add(group, label, indicator):
    r = {"Characteristic": group, "Category": label}
    for y in (2023, 2025):
        d = data[data.year == y].copy()
        d["_x"] = indicator(d)
        p, lo, hi, n = wprev(d, "_x")
        n_cat = int((d["_x"] == 1).sum())
        r[f"{y} n"] = f"{n_cat:,}"
        r[f"{y} % (95% CI)"] = f"{p:.1f} ({lo:.1f}\u2013{hi:.1f})"
    rows.append(r)


def ind(col, value):
    return lambda d: np.where(d[col].isna(), np.nan, (d[col] == value).astype(float))


add("Sex", "Female", ind("female", 1.0))
add("Sex", "Male", ind("female", 0.0))
for g, lab in [(1, "9th"), (2, "10th"), (3, "11th"), (4, "12th")]:
    add("Grade", lab, ind("grade", float(g)))
# race rows: one per label, matched across years by label text (codes differ by year)
def norm(s):
    return re.sub(r"[^a-z]", "", s.lower())


race_rows = {}
for y in (2023, 2025):
    d = data[data.year == y].copy()
    for code in sorted(d["race_num"].dropna().unique()):
        lab = LABELS[y].get(int(code), f"Code {int(code)} ({y})")
        d["_x"] = np.where(d["race_num"].isna(), np.nan, (d["race_num"] == code).astype(float))
        p, lo, hi, n = wprev(d, "_x")
        key = norm(lab) if int(code) in LABELS[y] else f"code{int(code)}_{y}"
        race_rows.setdefault(key, {"Characteristic": "Race and ethnicity", "Category": lab,
                                   "2023 n": "\u2014", "2023 % (95% CI)": "\u2014",
                                   "2025 n": "\u2014", "2025 % (95% CI)": "\u2014"})
        race_rows[key][f"{y} n"] = f"{int((d['_x'] == 1).sum()):,}"
        race_rows[key][f"{y} % (95% CI)"] = f"{p:.1f} ({lo:.1f}\u2013{hi:.1f})"
rows.extend(race_rows.values())

t = pd.DataFrame(rows)
t.to_csv(os.path.join(RES, "table1_demographics.csv"), index=False)

print("\nTable 1 - demographic rows (unweighted n, weighted % among students with a valid answer)\n")
print("| Characteristic | 2023 n | 2023 % (95% CI) | 2025 n | 2025 % (95% CI) |")
print("| --- | --- | --- | --- | --- |")
last = None
for _, r in t.iterrows():
    if r["Characteristic"] != last:
        print(f"| **{r['Characteristic']}** | | | | |")
        last = r["Characteristic"]
    print(f"| {r['Category']} | {r['2023 n']} | {r['2023 % (95% CI)']} | "
          f"{r['2025 n']} | {r['2025 % (95% CI)']} |")
print("\nSaved:", os.path.join(RES, "table1_demographics.csv"))
print("Copy everything from 'Table 1 - demographic rows' down and paste it to Claude.")
