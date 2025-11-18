# scoring.py
# Hybrid scoring system:
# - Chronic scores are PER ROW
# - Medication / Surgery / Accident / Hospital / Offwork are GLOBAL (one per proposer)

from typing import Dict, Any

# -------------------------------
# CHRONIC CONDITION SCORING
# -------------------------------

SEVERITY_SCORE = {
    "mild": 5,
    "moderate": 3,
    "severe": 1
}

def duration_score(years):
    if years is None:
        return 0
    try:
        y = float(years)
    except:
        return 0

    if y < 1:
        return 3
    if 1 <= y <= 5:
        return 2
    if 6 <= y <= 10:
        return 1
    return 0


def score_chronic_row(parsed_row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Scores chronic condition for a single row.
    parsed_row["conditions"] is a list of condition dicts.
    Only severity + duration contribute to the chronic score.
    """
    total = 0
    breakdown = []
    cond_list = parsed_row.get("conditions", [])[:5]

    for c in cond_list:
        sev = str(c.get("severity", "")).lower()
        dur = c.get("duration_years")

        s_score = SEVERITY_SCORE.get(sev, 0)
        d_score = duration_score(dur)
        c_total = s_score + d_score

        total += c_total

        breakdown.append({
            "name": c.get("name"),
            "severity": sev,
            "duration_years": dur,
            "severity_score": s_score,
            "duration_score": d_score,
            "condition_total": c_total
        })

    return {"chronic_total": total, "breakdown": breakdown}

# -------------------------------
# GLOBAL SCORING (ONCE PER PERSON)
# -------------------------------

def score_medication_global(adherence_raw):
    """ TRUE => 8, FALSE => 6 """
    v = str(adherence_raw).lower()
    return 8 if v in ["true", "1", "yes", "full"] else 6


SURGERY_SCORES = {
    "no_surgery": 6,
    "surgery_minor": 4,
    "surgery_major": 3,
    "surgery_critical": 2,
    "pending_minor_surgery": 4,
    "pending_major_surgery": 2,
    "multiple_major": 1
}

def score_surgery_global(flags: Dict[str, Any]):
    total = 0
    for key, pts in SURGERY_SCORES.items():
        if flags.get(key):
            total += pts
    return total


ACCIDENT_SCORES = {
    "accident_major_recent": 2,
    "accident_minor_old": 4,
    "pending_minor_surgery": 4,
    "pending_major_surgery": 2,
    "multiple_major": 1
}

def score_accident_global(flags: Dict[str, Any]):
    total = 0
    for key, pts in ACCIDENT_SCORES.items():
        if flags.get(key):
            total += pts
    return total


ADMISSION_SCORES = {
    "hospital_none": 6,
    "hospital_5yr": 5,
    "hospital_2to5": 4,
    "hospital_recent_major": 2,
    "hospital_icu_multiple": 1
}

def score_hospital_global(flags: Dict[str, Any]):
    scores = [pts for key, pts in ADMISSION_SCORES.items() if flags.get(key)]
    return max(scores) if scores else 0


OFFWORK_SCORES = {
    "offwork_none": 6,
    "offwork_1to2": 4,
    "offwork_3plus": 2
}

def score_offwork_global(flags: Dict[str, Any]):
    scores = [pts for key, pts in OFFWORK_SCORES.items() if flags.get(key)]
    return max(scores) if scores else 0


# -------------------------------
# FINAL HYBRID SCORING
# -------------------------------

def compute_final_proposer_score(chronic_sum, global_flags):
    """
    chronic_sum: sum of chronic scores from all rows
    global_flags: merged dictionary from parser across all rows
    """

    medication = score_medication_global(global_flags.get("adherence"))
    surgery = score_surgery_global(global_flags)
    accident = score_accident_global(global_flags)
    hospital = score_hospital_global(global_flags)
    offwork = score_offwork_global(global_flags)

    final_total = chronic_sum + medication + surgery + accident + hospital + offwork

    return {
        "medication_score": medication,
        "surgery_score": surgery,
        "accident_score": accident,
        "hospital_score": hospital,
        "offwork_score": offwork,
        "chronic_total": chronic_sum,
        "final_total_score": final_total
    }
