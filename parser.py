# parser.py
# Parses a single row (dict-like) from your pgAdmin table into the structured dict expected by engine.evaluate_proposer()
# Assumes current year = 2025 (per your environment)
import re
from datetime import datetime

CURRENT_YEAR = 2025

# -------------------------
# helpers
# -------------------------
def norm(s):
    if s is None:
        return ""
    return str(s).strip()

def lower(s):
    return norm(s).lower()

def to_bool(val):
    if val is None:
        return False
    v = str(val).strip().lower()
    return v in ("true", "yes", "1", "y", "t")

def to_int(val):
    try:
        return int(val)
    except:
        try:
            return int(float(val))
        except:
            return 0

def to_float(val):
    try:
        return float(val)
    except:
        return 0.0

def extract_year(text):
    """Return first 4-digit year found, else None"""
    if not text:
        return None
    m = re.search(r"\b(19|20)\d{2}\b", str(text))
    if m:
        return int(m.group(0))
    return None

def years_since(year):
    if not year:
        return None
    return max(0, CURRENT_YEAR - year)

def split_list_field(text):
    """Split by comma/semicolon and strip items"""
    if not text:
        return []
    parts = re.split(r"[;,]", str(text))
    return [p.strip() for p in parts if p.strip()]

# -------------------------
# complication keyword mapping
# -------------------------
COMPLICATION_KEYWORDS = {
    "dka": ["dka", "diabetic ketoacidosis"],
    "kidney_failure": ["kidney failure", "ckd", "chronic kidney", "ckd stage", "dialysis"],
    "dialysis": ["dialysis"],
    "stroke": ["stroke", "cva"],
    "mi": ["mi", "myocardial infarction", "heart attack"],
    "preeclampsia": ["preeclampsia"],
    "seizure": ["seizure", "epilepsy"],
    "respiratory_failure": ["respiratory failure", "copd", "needs oxygen"],
    "cancer_active": ["cancer", "chemotherapy", "radiotherapy", "metastatic"],
    "dvt": ["dvt", "deep vein thrombosis"],
    "mental_severe": ["schizophrenia", "bipolar", "severe depression", "psychosis"]
}

SURGERY_MINOR_KEYWORDS = ["appendix", "appendectomy", "minor", "laparoscopic", "skin biopsy", "mole removal"]
SURGERY_MAJOR_KEYWORDS = ["knee replacement", "hip replacement", "orthopedic", "abdominal", "laparotomy"]
SURGERY_CRITICAL_KEYWORDS = ["cardiac", "cardio", "neuro", "brain", "oncologic", "cancer surgery", "open heart", "cardiac surgery"]

HOSPITAL_MAJOR_KEYWORDS = ["icu", "intensive care", "major", "surgery", "operation"]
HOSPITAL_OLD_KEYWORDS = [">5", "more than 5", "5 years ago", "5+ years"]

# -------------------------
# parse recent tests details (BP avg & HbA1c)
# -------------------------
def parse_tests_details(text):
    """
    - Extract BP readings if present like 120/80 or 'bp: 120/80, 125/82, 118/79'
    - Compute average systolic and diastolic if three or more found (if only one, use it)
    - Extract HbA1c if present like 'hba1c: 6.8' or 'hbA1c 7%'
    Returns: dict with keys 'systolic_bp', 'diastolic_bp', 'hba1c'
    """
    out = {"systolic_bp": None, "diastolic_bp": None, "hba1c": None}
    if not text:
        return out

    txt = str(text).lower()

    # find all occurrences of BP patterns
    bps = re.findall(r"(\b\d{2,3})\s*/\s*(\d{2,3}\b)", txt)
    if bps:
        # convert to ints and average
        sys_list = [int(x[0]) for x in bps]
        dia_list = [int(x[1]) for x in bps]
        out["systolic_bp"] = sum(sys_list) / len(sys_list)
        out["diastolic_bp"] = sum(dia_list) / len(dia_list)

    # find hba1c (allow %)
    m = re.search(r"(hba1c|hba1c:|hb a1c)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?)", txt)
    if m:
        try:
            out["hba1c"] = float(m.group(2))
        except:
            out["hba1c"] = None
    else:
        # alternate pattern
        m2 = re.search(r"hba1c\s*=\s*([0-9]+(?:\.[0-9]+)?)", txt)
        if m2:
            out["hba1c"] = float(m2.group(1))

    return out

# -------------------------
# parse surgery details to set flags
# -------------------------
def parse_surgery_details(text):
    """
    Returns dict with:
      - surgeries: list of {name, year}
      - flags: no_surgery, surgery_minor, surgery_major, surgery_critical,
               pending_minor_surgery, pending_major_surgery, multiple_major
    """
    res = {
        "surgeries": [],
        "no_surgery": False,
        "surgery_minor": False,
        "surgery_major": False,
        "surgery_critical": False,
        "pending_minor_surgery": False,
        "pending_major_surgery": False,
        "multiple_major": False
    }

    if not text:
        res["no_surgery"] = True
        return res

    txt = str(text).lower()

    # pending
    if "pending" in txt or "awaiting" in txt:
        if "minor" in txt:
            res["pending_minor_surgery"] = True
        elif "major" in txt:
            res["pending_major_surgery"] = True
        else:
            # unknown pending: mark pending_major by default
            res["pending_major_surgery"] = True

    # split names by commas/semicolon
    parts = split_list_field(txt)
    for p in parts:
        yr = extract_year(p)
        name = re.sub(r"\b(19|20)\d{2}\b", "", p).strip(" -,:;")
        if not name:
            name = p
        res["surgeries"].append({"name": name, "year": yr})

        # detect type
        if any(k in p for k in SURGERY_CRITICAL_KEYWORDS):
            res["surgery_critical"] = True
        elif any(k in p for k in SURGERY_MAJOR_KEYWORDS):
            res["surgery_major"] = True
        elif any(k in p for k in SURGERY_MINOR_KEYWORDS):
            res["surgery_minor"] = True
        else:
            # fallback: if contains 'replacement' or 'repair' treat as major
            if "replacement" in p or "repair" in p or "reconstruction" in p:
                res["surgery_major"] = True

    # multiple major check
    major_count = sum(1 for s in res["surgeries"] if any(k in s["name"] for k in SURGERY_MAJOR_KEYWORDS + SURGERY_CRITICAL_KEYWORDS))
    if major_count >= 2:
        res["multiple_major"] = True

    # if there are surgeries but no category matched, set surgery_major True if >0
    if res["surgeries"] and not (res["surgery_minor"] or res["surgery_major"] or res["surgery_critical"]):
        # assume minor if phrasing suggests small; otherwise mark major
        res["surgery_major"] = True

    # no_surgery if none recorded and not pending
    if not res["surgeries"] and not res["pending_minor_surgery"] and not res["pending_major_surgery"]:
        res["no_surgery"] = True

    return res

# -------------------------
# parse complications details and set keyword flags
# -------------------------
def parse_complications_details(text):
    out = {"complications_raw": lower(text) or "none"}
    txt = lower(text)
    # set flags (default False)
    for key, kw_list in COMPLICATION_KEYWORDS.items():
        out[key] = False
        for kw in kw_list:
            if kw in txt:
                out[key] = True
                break
    return out

# -------------------------
# main parser function for a single row
# -------------------------
def parse_row(row):
    """
    row: dict-like, keys are column names from your CSV/pg table
    returns: dict formatted for engine.evaluate_proposer(category_id, data)
    """
    parsed = {}

    # basic ids
    parsed["qna_id"] = row.get("qna_id")
    parsed["proposer_id"] = row.get("proposer_id")
    parsed["category_id"] = row.get("category_id")

    # booleans from your table
    parsed["are_you_on_any_medication"] = to_bool(row.get("are_you_on_any_medication"))
    parsed["have_you_experienced_any_complications"] = to_bool(row.get("have_you_experienced_any_complications"))
    parsed["have_you_been_hospitalized"] = to_bool(row.get("have_you_been_hospitalized"))
    parsed["any_recent_tests"] = to_bool(row.get("any_recent_tests"))
    parsed["has_any_surgery_or_biopsy_been_performed"] = to_bool(row.get("has_any_surgery_or_biopsy_been_performed"))
    parsed["any_recurrences"] = to_bool(row.get("any_recurrences"))
    parsed["when_was_your_last_consultation"] = to_bool(row.get("when_was_your_last_consultation"))

    # numeric columns
    parsed["number_of_medication"] = to_int(row.get("number_of_medication"))
    parsed["number_of_hospitals_visited"] = to_int(row.get("number_of_hospitals_visited"))
    parsed["number_of_surgery_or_biopsy"] = to_int(row.get("number_of_surgery_or_biopsy"))

    # adherence (boolean column -> 'full' or 'partial')
    parsed["adherence"] = "full" if to_bool(row.get("adherence_to_medications")) else "partial"

    # diagnosis year and duration
    diag_year = extract_year(row.get("when_were_you_diagnosed_details"))
    parsed["diagnosis_year"] = diag_year
    parsed["duration_years_since_diagnosis"] = years_since(diag_year) if diag_year else None

    # last consultation
    last_consult_year = extract_year(row.get("when_was_you_last_consultation_details"))
    parsed["last_consultation_year"] = last_consult_year
    parsed["years_since_last_consultation"] = years_since(last_consult_year) if last_consult_year else None

    # medications details -> list and attempt to detect disease names in text (simple heuristic)
    med_details = norm(row.get("are_you_on_any_medication_details"))
    meds = split_list_field(med_details)
    parsed["medications_list"] = meds
    # try to add a condition name from medication if possible (e.g., 'metformin' -> diabetes)
    medication_to_condition = {
        "metformin": "diabetes",
        "insulin": "diabetes",
        "amlodipine": "hypertension",
        "atenolol": "hypertension",
        "statin": "hyperlipidemia",
        "atorvastatin": "hyperlipidemia",
        "levothyroxine": "thyroid",
        "salbutamol": "asthma",
        "budesonide": "asthma"
    }
    inferred_conditions = []
    for m in meds:
        ml = m.lower()
        for med_key, cond in medication_to_condition.items():
            if med_key in ml:
                inferred_conditions.append(cond)

    # conditions list (max 5) - because you asked to ignore sub_category, we infer
    conditions = []
    # if inferred_conditions available, create entries
    if inferred_conditions:
        # duration use diagnosis_year if available
        dur = parsed["duration_years_since_diagnosis"] or 0
        # unique
        seen = set()
        for c in inferred_conditions:
            if c in seen:
                continue
            seen.add(c)
            conditions.append({"name": c, "severity": "mild", "duration_years": dur})
            if len(conditions) >= 5:
                break
    # fallback: if user explicitly on medication True but no meds details, create a generic condition
    if parsed["are_you_on_any_medication"] and not conditions:
        dur = parsed["duration_years_since_diagnosis"] or 0
        conditions.append({"name": "on_medication", "severity": "mild", "duration_years": dur})

    parsed["conditions"] = conditions

    # complications
    comp_details = norm(row.get("have_you_experienced_any_complications_details"))
    comp_info = parse_complications_details(comp_details)
    parsed.update(comp_info)  # adds e.g., 'dka': True/False, 'kidney_failure', etc.
    parsed["complications_details"] = comp_details

    # hospital details parsing
    hosp_details = norm(row.get("have_you_been_hospitalized_details"))
    # attempt to extract last hospitalization year
    hosp_year = extract_year(hosp_details)
    parsed["last_hospitalization_year"] = hosp_year
    # flags for engine
    parsed["hospital_none"] = not parsed["have_you_been_hospitalized"]
    if hosp_year:
        yrs = years_since(hosp_year)
        if yrs > 5:
            parsed["hospital_5yr"] = True
            parsed["hospital_2to5"] = False
            parsed["hospital_recent_major"] = False
        elif 2 <= yrs <= 5:
            parsed["hospital_2to5"] = True
            parsed["hospital_5yr"] = False
            parsed["hospital_recent_major"] = False
        elif yrs < 1:
            # check if reason contains ICU/major keywords to mark recent major
            if any(k in hosp_details.lower() for k in HOSPITAL_MAJOR_KEYWORDS):
                parsed["hospital_recent_major"] = True
            else:
                # treat as recent non-major
                parsed["hospital_recent_major"] = True
            parsed["hospital_5yr"] = False
            parsed["hospital_2to5"] = False
        else:
            parsed["hospital_5yr"] = False
            parsed["hospital_2to5"] = False
            parsed["hospital_recent_major"] = False
    else:
        # if hospitalized True but no year, fallback to hospital_2to5 as conservative
        if parsed["have_you_been_hospitalized"]:
            parsed["hospital_2to5"] = True
            parsed["hospital_5yr"] = False
            parsed["hospital_recent_major"] = False
        else:
            parsed["hospital_5yr"] = False
            parsed["hospital_2to5"] = False
            parsed["hospital_recent_major"] = False

    # number_of_hospitals_visited driven flag (if 0 treat as none)
    parsed["number_of_hospitals_visited"] = to_int(row.get("number_of_hospitals_visited"))
    if parsed["number_of_hospitals_visited"] == 0:
        parsed["hospital_none"] = True

    # offwork / illness leave is not present in table -> leave offwork flags default False
    parsed["offwork_none"] = False
    parsed["offwork_1to2"] = False
    parsed["offwork_3plus"] = False

    # tests parsing
    tests_details = norm(row.get("any_recent_tests_details"))
    tests = parse_tests_details(tests_details)
    # set values only if found, else None
    parsed["systolic_bp"] = tests.get("systolic_bp") if tests.get("systolic_bp") is not None else None
    parsed["diastolic_bp"] = tests.get("diastolic_bp") if tests.get("diastolic_bp") is not None else None
    parsed["hba1c"] = tests.get("hba1c") if tests.get("hba1c") is not None else None

    # surgery parse
    surgery_text = norm(row.get("has_any_surgery_or_biopsy_been_performed_details"))
    surg_info = parse_surgery_details(surgery_text)
    parsed.update({
        "surgeries": surg_info["surgeries"],
        "no_surgery": surg_info["no_surgery"],
        "surgery_minor": surg_info["surgery_minor"],
        "surgery_major": surg_info["surgery_major"],
        "surgery_critical": surg_info["surgery_critical"],
        "pending_minor_surgery": surg_info["pending_minor_surgery"],
        "pending_major_surgery": surg_info["pending_major_surgery"],
        "multiple_major": surg_info["multiple_major"]
    })

    # number_of_surgery_or_biopsy (explicit)
    parsed["number_of_surgery_or_biopsy"] = to_int(row.get("number_of_surgery_or_biopsy"))

    # recurrence
    parsed["any_recurrences_details"] = norm(row.get("any_recurrences_details"))
    parsed["any_recurrences"] = to_bool(row.get("any_recurrences"))

    # last consultation details
    parsed["when_was_your_last_consultation_details"] = norm(row.get("when_was_your_last_consultation_details"))

    # store raw fields useful for debugging/reference
    parsed["raw_sub_category"] = norm(row.get("sub_category"))
    parsed["raw_medication_details"] = med_details
    parsed["raw_hospital_details"] = hosp_details
    parsed["raw_tests_details"] = tests_details
    parsed["raw_surgery_details"] = surgery_text

    # ensure engine fields exist (defaults)
    for k in ["hospital_none", "hospital_5yr", "hospital_2to5", "hospital_recent_major", "hospital_icu_multiple",
              "no_surgery", "surgery_minor", "surgery_major", "surgery_critical",
              "pending_minor_surgery", "pending_major_surgery", "multiple_major"]:
        if k not in parsed:
            parsed[k] = False

    return parsed
