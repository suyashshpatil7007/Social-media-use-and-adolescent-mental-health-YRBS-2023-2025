"""
YRBS 2023 + 2025: DOWNLOAD + ANALYSIS in one cell.
Paste this whole file into ONE Kaggle or Colab cell and run it.

If CDC blocks the download (403 Forbidden), download these 6 files in your own
browser and upload them (Kaggle: Input -> + Add Input -> Upload; Colab: a Google
Drive folder named yrbs_upload). Then run the cell again.
  https://www.cdc.gov/yrbs/files/2025/XXH2025_YRBS_Data.dat
  https://www.cdc.gov/yrbs/files/2025/2025XXH-SAS-Input-Program.sas
  https://www.cdc.gov/yrbs/files/2025/2025XXH-Formats-Program.sas
  https://www.cdc.gov/yrbs/files/2023/XXH2023_YRBS_Data.dat
  https://www.cdc.gov/yrbs/files/2023/2023XXH-SAS-Input-Program.sas
  https://www.cdc.gov/yrbs/files/2023/2023XXH-Formats-Program.sas
"""
"""
Download YRBS 2023 + 2025 (U.S. national high school) and convert to CSV.
Runs on Kaggle, Google Colab, or your own computer. Resumable.

What it does
------------
1. Downloads the data file (.dat), SAS input program, SAS formats program and
   Data User's Guide for each year. Files already downloaded are skipped, and a
   half-downloaded file continues from where it stopped.
2. Reads the column positions from the SAS input program and converts the
   fixed-width .dat file into  yrbs_2023.csv  and  yrbs_2025.csv.
3. Saves everything to Google Drive (folder: yrbs_data).

Kaggle: turn Internet ON in notebook settings. To save to Google Drive, add the
Kaggle secret RCLONE_CONF (same setup as the Reddit script). Without it, files
stay in /kaggle/working/yrbs_data (download them from the Output tab).
Colab: Google Drive is mounted automatically.
"""

import os
import re
import sys
import shutil
import subprocess

FILES = {
    2025: {
        "data": "https://www.cdc.gov/yrbs/files/2025/XXH2025_YRBS_Data.dat",
        "sas_input": "https://www.cdc.gov/yrbs/files/2025/2025XXH-SAS-Input-Program.sas",
        "sas_formats": "https://www.cdc.gov/yrbs/files/2025/2025XXH-Formats-Program.sas",
        "guide": "https://www.cdc.gov/yrbs/files/2025/2025-YRBS-Data-Users-Guide-Final.pdf",
    },
    2023: {
        "data": "https://www.cdc.gov/yrbs/files/2023/XXH2023_YRBS_Data.dat",
        "sas_input": "https://www.cdc.gov/yrbs/files/2023/2023XXH-SAS-Input-Program.sas",
        "sas_formats": "https://www.cdc.gov/yrbs/files/2023/2023XXH-Formats-Program.sas",
        "guide": "https://www.cdc.gov/yrbs/media/pdf/2023/2023_National_YRBS_Data_Users_Guide508.pdf",
    },
}

DRIVE_FOLDER = "yrbs_data"
RCLONE_REMOTE = "gdrive"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.cdc.gov/yrbs/data/index.html",
}
# Files the analysis cannot work without (the guides are optional).
REQUIRED = ("data", "sas_input")
# Folders searched for files you uploaded yourself (Kaggle dataset / Drive folder).
UPLOAD_DIRS = ["/kaggle/input", "/content/drive/MyDrive/yrbs_upload",
               "/content/drive/MyDrive/yrbs_data/upload", os.path.abspath("yrbs_upload")]


def run(cmd, check=False):
    print("$", cmd)
    return subprocess.run(cmd, shell=True, check=check)


# ---------------- where to save ----------------
IN_KAGGLE = os.path.exists("/kaggle")
IN_COLAB = (not IN_KAGGLE) and ("google.colab" in sys.modules or os.path.exists("/content"))
USE_RCLONE = False

if IN_COLAB:
    from google.colab import drive  # type: ignore
    drive.mount("/content/drive")
    OUT = f"/content/drive/MyDrive/{DRIVE_FOLDER}"
elif IN_KAGGLE:
    OUT = f"/kaggle/working/{DRIVE_FOLDER}"
    try:
        from kaggle_secrets import UserSecretsClient  # type: ignore
        conf = UserSecretsClient().get_secret("RCLONE_CONF")
        os.makedirs(os.path.expanduser("~/.config/rclone"), exist_ok=True)
        with open(os.path.expanduser("~/.config/rclone/rclone.conf"), "w") as f:
            f.write(conf)
        if shutil.which("rclone") is None:
            run("curl -s https://rclone.org/install.sh | bash")
        USE_RCLONE = True
    except Exception:
        print("No RCLONE_CONF secret: files will stay in /kaggle/working only.")
else:
    OUT = os.path.abspath(DRIVE_FOLDER)

os.makedirs(OUT, exist_ok=True)


def drive_pull():
    if USE_RCLONE:
        run(f'rclone copy "{RCLONE_REMOTE}:{DRIVE_FOLDER}" "{OUT}"')


def drive_push():
    if USE_RCLONE:
        run(f'rclone copy "{OUT}" "{RCLONE_REMOTE}:{DRIVE_FOLDER}"')


# ---------------- resumable download ----------------
import requests


def find_uploaded(name):
    """Look for a file you uploaded yourself (any sub-folder of UPLOAD_DIRS)."""
    import glob
    for base in UPLOAD_DIRS:
        if os.path.isdir(base):
            hits = glob.glob(os.path.join(base, "**", name), recursive=True)
            if hits:
                return hits[0]
    return None


def download(url, dest):
    """Get url into dest: already there -> skip; uploaded copy -> use it;
    otherwise download (resumable). Returns True on success."""
    name = os.path.basename(dest)
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"[skip] {name} already there")
        return True
    up = find_uploaded(name)
    if up:
        shutil.copy(up, dest)
        print(f"[ok] {name} taken from your upload: {up}")
        return True

    try:
        head = requests.head(url, headers=HEADERS, allow_redirects=True, timeout=60)
        total = int(head.headers.get("Content-Length", 0)) if head.ok else 0
    except Exception:
        total = 0

    part = dest + ".part"
    for attempt in range(1, 4):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        hdrs = dict(HEADERS)
        if have:
            hdrs["Range"] = f"bytes={have}-"
        try:
            with requests.get(url, headers=hdrs, stream=True, timeout=120) as r:
                if have and r.status_code != 206:   # server ignored Range: restart
                    have = 0
                    mode = "wb"
                else:
                    mode = "ab" if have else "wb"
                r.raise_for_status()
                with open(part, mode) as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            if total and os.path.getsize(part) != total:
                raise IOError("incomplete download")
            os.replace(part, dest)
            print(f"[ok] {name} ({os.path.getsize(dest)/1e6:.1f} MB)")
            return True
        except Exception as e:
            print(f"  attempt {attempt}/3 for {name}: {e}")
            if "403" in str(e):          # blocked by the site: retrying won't help
                break
    if os.path.exists(part):
        os.remove(part)
    return False


# ---------------- read column positions from SAS input program ----------------
def strip_sas_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)              # /* ... */
    text = re.sub(r"(?m)(^|;)\s*\*[^;]*;", r"\1", text)              # * ... ;
    return text


ITEM = re.compile(
    r"(?:@\s*(\d+)\s+)?"                    # optional @position
    r"([A-Za-z_]\w*)\s*(\$)?\s*"            # variable name, optional $
    r"(?:(\d+)\s*-\s*(\d+)"                 # column range  17-17
    r"|\$?(\d+)\.(\d*)"                     # informat      $1.  or 10.4
    r"|(\d+)(?![\d.]))"                     # single column 17
)


def parse_block(block):
    cols, pos = [], 1
    for m in ITEM.finditer(block):
        at, name, _, s, e, w, _, single = m.groups()
        if at:
            pos = int(at)
        if s:
            start, end = int(s), int(e)
        elif w:
            start, end = pos, pos + int(w) - 1
        else:
            start = end = int(single)
        if end < start:
            continue
        cols.append((name, start, end))
        pos = end + 1
    return cols


def parse_sas_input(sas_path):
    """Return list of (name, start, end), 1-based inclusive, from the SAS INPUT
    statement. Comments are removed first; if several INPUT statements exist,
    the one with the most variables is used."""
    text = strip_sas_comments(open(sas_path, encoding="latin-1").read())
    blocks = re.findall(r"(?:^|;)\s*input\b(.*?);", text, flags=re.I | re.S | re.M)
    best = max((parse_block(b) for b in blocks), key=len, default=[])
    return best


import pandas as pd


def convert(year, files):
    csv_path = os.path.join(OUT, f"yrbs_{year}.csv")
    if os.path.exists(csv_path):
        old = pd.read_csv(csv_path, nrows=5)
        if len(old) > 0 and old.shape[1] > 20:
            print(f"[skip] yrbs_{year}.csv already exists")
            return old
        os.remove(csv_path)                      # earlier failed conversion
    cols = parse_sas_input(files["sas_input"])
    if len(cols) < 20:
        print("Columns read:", cols[:10])
        print("----- first 60 lines of the SAS input program -----")
        print("\n".join(open(files["sas_input"], encoding="latin-1").read().splitlines()[:60]))
        raise SystemExit("Could not read column positions. Copy the lines above and send them to Claude.")
    print(f"  read positions of {len(cols)} variables, e.g. {cols[:3]} ... {cols[-2:]}")
    names = [c[0] for c in cols]
    colspecs = [(c[1] - 1, c[2]) for c in cols]
    df = pd.read_fwf(files["data"], colspecs=colspecs, names=names,
                     dtype=str, encoding="latin-1")
    df = df.apply(lambda s: s.str.strip())
    for c in df.columns:                       # make numeric where possible
        conv = pd.to_numeric(df[c], errors="coerce")
        if conv.notna().sum() >= df[c].notna().sum() * 0.99:
            df[c] = conv
    df = df.dropna(how="all", subset=names)
    if len(df) == 0:
        raise SystemExit(f"{year}: the .dat file gave 0 rows. Check the upload is the real data file.")
    df.insert(0, "survey_year", year)
    tmp = csv_path + ".tmp"
    df.to_csv(tmp, index=False)
    os.replace(tmp, csv_path)
    print(f"[ok] yrbs_{year}.csv: {len(df):,} students x {df.shape[1]} variables")
    return df


def download_main():
    drive_pull()
    # ---- get all files first ----
    local_all, missing = {}, []
    for year, urls in FILES.items():
        print(f"\n===== YRBS {year} =====")
        ydir = os.path.join(OUT, "raw", str(year))
        os.makedirs(ydir, exist_ok=True)
        local_all[year] = {}
        for kind, url in urls.items():
            dest = os.path.join(ydir, os.path.basename(url))
            if download(url, dest):
                local_all[year][kind] = dest
            elif kind in REQUIRED:
                missing.append(url)
        drive_push()

    if missing:
        print("\n" + "!" * 70)
        print("CDC blocked the download from this server. Do this instead:")
        print(" 1. On YOUR computer, open each link below in a browser to download it:")
        for u in missing:
            print("      " + u)
        print(" 2a. Kaggle: right panel -> Input -> '+ Add Input' -> Upload ->")
        print("     drop the files in, name the dataset (e.g. yrbs-raw) -> Create.")
        print(" 2b. Colab: upload them to a Google Drive folder named  yrbs_upload")
        print(" 3. Run this cell again. Uploaded files are found automatically.")
        print("!" * 70)
        raise SystemExit("Missing files - see instructions above.")

    for year, local in local_all.items():
        print(f"\n===== converting YRBS {year} =====")
        df = convert(year, local)
        drive_push()
        print("First variables:", list(df.columns)[:15])
        for v in ["WEIGHT", "weight", "STRATUM", "stratum", "PSU", "psu"]:
            if v in df.columns:
                print(f"  found survey-design variable: {v}")

    print("\nDone. Files are in Google Drive folder:", DRIVE_FOLDER)
    print("  yrbs_2023.csv, yrbs_2025.csv, plus raw/ (data, SAS programs, user's guides)")




# ======================================================================
# PART 2: ANALYSIS
# ======================================================================
"""
YRBS 2023 + 2025 analysis

Research question
-----------------
Did the association between frequent social media use and (a) persistent
sadness/hopelessness and (b) suicide risk weaken from 2023 to 2025, and do
insufficient sleep or electronic bullying explain the association / the change?

Run AFTER yrbs_download.py. Reads  yrbs_data/yrbs_2023.csv, yrbs_2025.csv  and
the SAS programs in yrbs_data/raw/<year>/  (used to find variables by their
question wording, because question numbers differ between years).

Outputs (in yrbs_data/results/):
  variable_map.csv        which question was used for each concept, per year
  table1_prevalence.csv   weighted prevalence (95% CI) of every measure, by year
  table2_pr_by_year.csv   adjusted prevalence ratios for social media use, each
                          year, plus the ratio of PRs (2025 vs 2023) = interaction
  table3_mediation.csv    how much the social media PR shrinks after adding sleep
                          and e-bullying, by year, with bootstrap 95% CIs
  table4_mediators.csv    prevalence of the mediators by year and social media group

Method notes for the paper
--------------------------
* Modified Poisson regression (log link, robust SE) -> adjusted prevalence
  ratios, as CDC uses for YRBS.
* Survey weights normalised to mean 1 within each year. Standard errors are
  design-based (Taylor linearisation): PSU score totals centred within stratum
  (strata nested in year), i.e. the same estimator as R's
  svydesign(ids=~psu, strata=~stratum, weights=~weight, nest=TRUE) + svyglm.
  Reviewers know R's `survey` package well, so cross-check the main Table 2
  models there once; numbers should agree closely.
* Mediation = change-in-estimate (difference method) with a cluster bootstrap.
  Cross-sectional data: describe this as "statistical mediation / attenuation",
  not causal mediation.
"""

import os
import re
import sys
import glob
import shutil
import subprocess
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ============================ SETTINGS ============================
DRIVE_FOLDER = "yrbs_data"
RCLONE_REMOTE = "gdrive"
N_BOOT = 300            # bootstrap replicates for mediation CIs (300-1000)
SEED = 2026

# Social media cut-offs on the raw question (codes from the questionnaire):
# 1 do not use, 2 few times a month, 3 once a week, 4 few times a week,
# 5 once a day, 6 several times a day, 7 about once an hour, 8 more than once an hour
SM_HOURLY_MIN_CODE = 7      # main exposure: hourly or more (CDC's 2025 definition)
SM_FREQUENT_MIN_CODE = 6    # sensitivity: several times a day or more

# If automatic matching picks a wrong question, set it here, e.g.
# MANUAL = {2023: {"social_media": "Q80"}, 2025: {}}
MANUAL = {2023: {}, 2025: {}}
# ==================================================================

# Concepts -> words that appear in the question label (all must appear).
CONCEPTS = {
    "social_media":   [["social media", "how often"], ["often", "use social media"]],
    "sad":            [["sad or hopeless"], ["sad", "hopeless"]],
    "consider_suic":  [["seriously consider", "suicide"]],
    "plan_suic":      [["make a plan", "suicide"], ["plan about how", "suicide"]],
    "attempt_suic":   [["attempt", "suicide", "times"], ["actually attempt", "suicide"]],
    "ebully":         [["electronically bullied"]],
    "sleep":          [["sleep", "school night"], ["hours of sleep"]],
    "sex":            [["what is your sex"], ["your sex"]],
    "grade":          [["what grade"], ["grade are you in"]],
    "age":            [["how old are you"]],
}
# Question numbers from each year's CDC Data User's Guide. These are used first;
# label matching from the SAS programs is only a backup.
KNOWN = {
    2025: {"social_media": "Q77", "sad": "Q26", "consider_suic": "Q27",
           "plan_suic": "Q28", "attempt_suic": "Q29", "ebully": "Q24",
           "sleep": "Q83", "sex": "Q2", "grade": "Q3", "age": "Q1"},
    2023: {"social_media": "Q80", "sad": "Q26", "consider_suic": "Q27",
           "plan_suic": "Q28", "attempt_suic": "Q29", "ebully": "Q25",
           "sleep": "Q85", "sex": "Q2", "grade": "Q3", "age": "Q1"},
}


def run(cmd):
    print("$", cmd)
    subprocess.run(cmd, shell=True)


# ---------------- locate data ----------------
IN_KAGGLE = os.path.exists("/kaggle")
IN_COLAB = (not IN_KAGGLE) and ("google.colab" in sys.modules or os.path.exists("/content"))
if IN_COLAB:
    from google.colab import drive  # type: ignore
    drive.mount("/content/drive")
    BASE = f"/content/drive/MyDrive/{DRIVE_FOLDER}"
elif IN_KAGGLE:
    BASE = f"/kaggle/working/{DRIVE_FOLDER}"
    if not os.path.exists(os.path.join(BASE, "yrbs_2025.csv")):
        try:
            from kaggle_secrets import UserSecretsClient  # type: ignore
            conf = UserSecretsClient().get_secret("RCLONE_CONF")
            os.makedirs(os.path.expanduser("~/.config/rclone"), exist_ok=True)
            open(os.path.expanduser("~/.config/rclone/rclone.conf"), "w").write(conf)
            if shutil.which("rclone") is None:
                run("curl -s https://rclone.org/install.sh | bash")
            run(f'rclone copy "{RCLONE_REMOTE}:{DRIVE_FOLDER}" "{BASE}"')
        except Exception as e:
            print("Could not pull from Drive:", e)
else:
    BASE = os.environ.get("YRBS_BASE", os.path.abspath(DRIVE_FOLDER))

RES = os.path.join(BASE, "results")
os.makedirs(RES, exist_ok=True)

try:
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
except ImportError:
    run(f"{sys.executable} -m pip install -q statsmodels")
    import statsmodels.api as sm
    import statsmodels.formula.api as smf


# ---------------- variable matching ----------------
def read_labels(year):
    """Collect {VAR: label text} from the SAS programs of that year."""
    labels = {}
    for p in glob.glob(os.path.join(BASE, "raw", str(year), "*.sas")):
        txt = open(p, encoding="latin-1").read()
        for var, lab in re.findall(r"\b(Q\d+|QN\d+|[A-Za-z]\w*)\s*=\s*[\"']([^\"']{6,})[\"']", txt):
            labels.setdefault(var.upper(), lab)
    return labels


def match_vars(year, df):
    labels = read_labels(year)
    cols = {c.upper(): c for c in df.columns}
    found = {}
    for concept, v in KNOWN.get(year, {}).items():
        if v in cols:
            found[concept] = (v, labels.get(v, "(number from CDC Data User's Guide)"))
    for concept, alternatives in CONCEPTS.items():
        if concept in found:
            continue
        hit = None
        for words in alternatives:
            cands = [v for v, lab in labels.items()
                     if re.fullmatch(r"Q\d+", v) and v in cols
                     and all(w in lab.lower() for w in words)]
            if cands:
                hit = sorted(cands, key=lambda v: int(v[1:]))[0]
                break
        found[concept] = (hit, labels.get(hit, "") if hit else "")
    found = {c: found.get(c, (None, "")) for c in CONCEPTS}
    for concept, v in MANUAL.get(year, {}).items():
        found[concept] = (v.upper(), "(set manually)")
    missing = [c for c, (v, _) in found.items() if v is None]
    return found, missing, cols


def to_num(s):
    """YRBS answers may be stored as 1..8 or A..H."""
    if s.dtype == object:
        s = s.astype(str).str.strip().str.upper()
        letters = {ch: i + 1 for i, ch in enumerate("ABCDEFGHIJ")}
        s = s.map(lambda x: letters.get(x, x))
    return pd.to_numeric(s, errors="coerce")


def build_year(year):
    path = os.path.join(BASE, f"yrbs_{year}.csv")
    df = pd.read_csv(path, low_memory=False)
    found, missing, cols = match_vars(year, df)
    print(f"\n--- {year}: {len(df):,} rows ---")
    for c, (v, lab) in found.items():
        print(f"  {c:14s} -> {v}  {lab[:70]}")
    need = ["social_media", "sad", "consider_suic", "ebully", "sleep", "sex", "grade"]
    if any(c in missing for c in need):
        raise SystemExit(f"{year}: could not find {missing}. Look the question numbers up "
                         f"in the {year} Data User's Guide and set them in MANUAL.")

    def g(concept):
        return to_num(df[cols[found[concept][0]]])

    out = pd.DataFrame({"year": year}, index=df.index)
    sm_raw = g("social_media")
    out["sm_code"] = sm_raw
    out["sm_hourly"] = np.where(sm_raw.isna(), np.nan, (sm_raw >= SM_HOURLY_MIN_CODE).astype(float))
    out["sm_frequent"] = np.where(sm_raw.isna(), np.nan, (sm_raw >= SM_FREQUENT_MIN_CODE).astype(float))
    # yes/no items: code 1 = yes, 2 = no
    for c in ["sad", "consider_suic", "ebully"]:
        x = g(c)
        out[c] = np.where(x.isna(), np.nan, (x == 1).astype(float))
    if found["plan_suic"][0]:
        x = g("plan_suic")
        out["plan_suic"] = np.where(x.isna(), np.nan, (x == 1).astype(float))
    if found["attempt_suic"][0]:
        x = g("attempt_suic")       # 1 = 0 times; 2+ = 1 or more times
        out["attempt_suic"] = np.where(x.isna(), np.nan, (x >= 2).astype(float))
    # sleep: 1 = 4h or less, 2 = 5h, 3 = 6h, 4 = 7h, 5 = 8h, 6 = 9h, 7 = 10h+
    x = g("sleep")
    out["short_sleep"] = np.where(x.isna(), np.nan, (x <= 4).astype(float))
    x = g("sex")
    out["female"] = np.where(x.isin([1, 2]), (x == 1).astype(float), np.nan)
    x = g("grade")
    out["grade"] = np.where(x.isin([1, 2, 3, 4]), x, np.nan)
    race_col = next((cols[k] for k in ["RACEETH", "RACE7", "RACE4"] if k in cols), None)
    out["raceeth"] = df[race_col].astype(str).str.strip() if race_col else "all"
    out["raceeth"] = out["raceeth"].replace({"nan": np.nan, "": np.nan})
    # race codes changed meaning in 2025 (new combined race/ethnicity question),
    # so make each year's codes separate categories: "2023_5", "2025_7", ...
    rnum = pd.to_numeric(out["raceeth"], errors="coerce")
    out["raceeth"] = np.where(rnum.isna(), np.nan,
                              str(year) + "_" + rnum.fillna(0).astype(int).astype(str))
    for k in ["WEIGHT", "STRATUM", "PSU"]:
        if k not in cols:
            raise SystemExit(f"{year}: column {k} not found. Columns: {list(df.columns)[:40]}")
    out["weight"] = pd.to_numeric(df[cols["WEIGHT"]], errors="coerce")
    out["stratum"] = df[cols["STRATUM"]].astype(str)
    out["psu"] = df[cols["PSU"]].astype(str)
    out["weight"] = out["weight"] / out["weight"].mean()   # mean 1 within year
    vm = pd.DataFrame([(year, c, v, lab) for c, (v, lab) in found.items()],
                      columns=["year", "concept", "variable", "label"])
    return out, vm


# ---------------- model helpers ----------------
def design_meat(U, d):
    """Taylor-linearisation variance of a sum of scores U (n x k):
    PSU totals, centred within stratum, scaled by n_h/(n_h-1) (with-replacement
    PSU design, as in R survey::svydesign(ids=~psu, strata=~stratum, nest=TRUE)).
    Strata are made unique per year. Strata with a single PSU contribute 0."""
    U = np.asarray(U, dtype=float)
    if U.ndim == 1:
        U = U[:, None]
    strat = (d["year"].astype(str) + "_" + d["stratum"]).values
    psu = (pd.Series(strat) + "_" + d["psu"].values).values
    tot = pd.DataFrame(U).groupby(psu).sum()
    s_of_psu = pd.Series(strat, index=psu).groupby(level=0).first().reindex(tot.index)
    V = np.zeros((U.shape[1], U.shape[1]))
    for s, block in tot.groupby(s_of_psu.values):
        nh = len(block)
        if nh < 2:
            continue
        c = block.values - block.values.mean(axis=0)
        V += nh / (nh - 1) * c.T @ c
    return V


class PRFit:
    def __init__(self, params, cov):
        from scipy import stats
        self.params = params
        self._cov = cov
        z = params / np.sqrt(np.diag(cov.values))
        self.pvalues = pd.Series(2 * stats.norm.sf(np.abs(z)), index=params.index)

    def cov_params(self):
        return self._cov


def fit_pr(formula, d, se=True):
    """Weighted modified-Poisson (pseudo-likelihood) -> log prevalence ratios,
    with design-based (strata + PSU) sandwich covariance."""
    m = smf.glm(formula, data=d, family=sm.families.Poisson(),
                var_weights=d["weight"])
    r = m.fit()
    if not se:
        return r
    rows = m.data.row_labels
    dd = d.loc[rows]
    X, y, w = m.exog, m.endog, dd["weight"].values
    mu = r.mu
    B = (X * (w * mu)[:, None]).T @ X
    Binv = np.linalg.pinv(B)
    U = X * (w * (y - mu))[:, None]
    cov = Binv @ design_meat(U, dd) @ Binv
    names = r.params.index
    return PRFit(r.params, pd.DataFrame(cov, index=names, columns=names))


def lincom(res, terms):
    """exp(sum of coefficients) with 95% CI."""
    names = list(res.params.index)
    L = np.zeros(len(names))
    for t in terms:
        L[names.index(t)] = 1
    est = L @ res.params.values
    se = np.sqrt(L @ res.cov_params().values @ L)
    return np.exp(est), np.exp(est - 1.96 * se), np.exp(est + 1.96 * se), est, se


def wprev(d, var):
    dd = d[[var, "weight", "year", "stratum", "psu"]].dropna()
    if dd.empty:
        return np.nan, np.nan, np.nan, 0
    w, y = dd["weight"].values, dd[var].values
    p = (w * y).sum() / w.sum()
    se = np.sqrt(design_meat(w * (y - p) / w.sum(), dd)[0, 0])
    return 100 * p, 100 * max(p - 1.96 * se, 0), 100 * min(p + 1.96 * se, 1), len(dd)


COVARS = "female + C(grade) + C(raceeth)"


def main():
    parts, maps = [], []
    for y in (2023, 2025):
        d, vm = build_year(y)
        parts.append(d)
        maps.append(vm)
    data = pd.concat(parts, ignore_index=True)
    data["y2025"] = (data["year"] == 2025).astype(float)
    pd.concat(maps).to_csv(os.path.join(RES, "variable_map.csv"), index=False)
    print("\nCheck variable_map.csv against both Data User's Guides before using results.")

    outcomes = [o for o in ["sad", "consider_suic", "plan_suic", "attempt_suic"]
                if o in data.columns]

    # ---- Table 1: weighted prevalence by year ----
    rows = []
    for v in ["sm_hourly", "sm_frequent", "short_sleep", "ebully"] + outcomes:
        for y in (2023, 2025):
            p, lo, hi, n = wprev(data[data.year == y], v)
            rows.append([v, y, n, round(p, 1), round(lo, 1), round(hi, 1)])
    t1 = pd.DataFrame(rows, columns=["measure", "year", "n", "pct", "ci_low", "ci_high"])
    t1.to_csv(os.path.join(RES, "table1_prevalence.csv"), index=False)
    print("\nTable 1 - weighted prevalence (%)\n", t1.to_string(index=False))

    # ---- Table 2: PR of social media by year + interaction ----
    rows = []
    for exposure in ["sm_hourly", "sm_frequent"]:
        for o in outcomes:
            d = data.dropna(subset=[o, exposure, "female", "grade", "raceeth", "weight"])
            res = fit_pr(f"{o} ~ {exposure} * y2025 + {COVARS}", d)
            pr23 = lincom(res, [exposure])
            pr25 = lincom(res, [exposure, f"{exposure}:y2025"])
            ratio = lincom(res, [f"{exposure}:y2025"])
            p_int = res.pvalues[f"{exposure}:y2025"]
            rows.append([exposure, o, len(d),
                         *[round(x, 2) for x in pr23[:3]],
                         *[round(x, 2) for x in pr25[:3]],
                         *[round(x, 2) for x in ratio[:3]], round(p_int, 4)])
    t2 = pd.DataFrame(rows, columns=[
        "exposure", "outcome", "n",
        "PR_2023", "PR_2023_low", "PR_2023_high",
        "PR_2025", "PR_2025_low", "PR_2025_high",
        "ratio_PR_2025_vs_2023", "ratio_low", "ratio_high", "p_interaction"])
    t2.to_csv(os.path.join(RES, "table2_pr_by_year.csv"), index=False)
    print("\nTable 2 - adjusted prevalence ratios\n", t2.to_string(index=False))

    # ---- Table 3: mediation (change in estimate) by year, cluster bootstrap ----
    rng = np.random.default_rng(SEED)
    rows = []
    med_sets = {"sleep": "short_sleep", "ebully": "ebully",
                "both": "short_sleep + ebully"}
    for o in outcomes[:2]:                         # sadness and considered suicide
        for y in (2023, 2025):
            d = data[(data.year == y)].dropna(subset=[o, "sm_hourly", "short_sleep", "ebully",
                                                     "female", "grade", "raceeth", "weight"])
            d = d.reset_index(drop=True)

            def attenuation(dd):
                b0 = fit_pr(f"{o} ~ sm_hourly + {COVARS}", dd, se=False).params["sm_hourly"]
                out = {}
                for k, m in med_sets.items():
                    b1 = fit_pr(f"{o} ~ sm_hourly + {m} + {COVARS}", dd, se=False).params["sm_hourly"]
                    out[k] = (b0, b1, 100 * (b0 - b1) / b0 if b0 != 0 else np.nan)
                return out

            point = attenuation(d)
            # bootstrap: resample PSUs within strata
            groups = {k: idx.values for k, idx in d.groupby(["stratum", "psu"]).groups.items()}
            by_stratum = {}
            for (s, p), idx in groups.items():
                by_stratum.setdefault(s, []).append(idx)
            boots = {k: [] for k in med_sets}
            for _ in range(N_BOOT):
                idx = []
                for s, psus in by_stratum.items():
                    pick = rng.integers(0, len(psus), len(psus))
                    idx.extend(np.concatenate([psus[i] for i in pick]))
                try:
                    a = attenuation(d.iloc[idx].reset_index(drop=True))
                    for k in med_sets:
                        boots[k].append(a[k][2])
                except Exception:
                    continue
            for k in med_sets:
                b0, b1, pct = point[k]
                bs = np.array(boots[k])
                bs = bs[np.isfinite(bs)]
                lo, hi = (np.percentile(bs, [2.5, 97.5]) if len(bs) > 20 else (np.nan, np.nan))
                rows.append([o, y, k, len(d), round(np.exp(b0), 2), round(np.exp(b1), 2),
                             round(pct, 1), round(lo, 1), round(hi, 1), len(bs)])
            print(f"  mediation done: {o} {y}")
    t3 = pd.DataFrame(rows, columns=["outcome", "year", "mediators", "n", "PR_total",
                                     "PR_adjusted_for_mediators", "pct_attenuation",
                                     "boot_ci_low", "boot_ci_high", "boot_reps"])
    t3.to_csv(os.path.join(RES, "table3_mediation.csv"), index=False)
    print("\nTable 3 - attenuation of the social media PR by mediators\n", t3.to_string(index=False))

    # ---- Table 4: mediators by year and social media group ----
    rows = []
    for v in ["short_sleep", "ebully"]:
        for y in (2023, 2025):
            for g in (0.0, 1.0):
                p, lo, hi, n = wprev(data[(data.year == y) & (data.sm_hourly == g)], v)
                rows.append([v, y, "hourly+" if g else "less", n, round(p, 1), round(lo, 1), round(hi, 1)])
    t4 = pd.DataFrame(rows, columns=["mediator", "year", "social_media", "n", "pct", "ci_low", "ci_high"])
    t4.to_csv(os.path.join(RES, "table4_mediators.csv"), index=False)
    print("\nTable 4 - mediators by year and social media group\n", t4.to_string(index=False))

    if IN_KAGGLE and shutil.which("rclone"):
        run(f'rclone copy "{BASE}" "{RCLONE_REMOTE}:{DRIVE_FOLDER}"')
    print("\nAll tables saved in", RES)


if __name__ == "__main__":
    print("=" * 60, "\nSTEP 1: DOWNLOAD\n" + "=" * 60)
    download_main()
    print("=" * 60, "\nSTEP 2: ANALYSIS\n" + "=" * 60)
    main()
