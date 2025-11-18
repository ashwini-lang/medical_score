# main.py (FINAL CLEAN, MINIMAL OUTPUT VERSION)

import os
import json
from collections import defaultdict
from dotenv import load_dotenv
from pathlib import Path

# Load .env
load_dotenv(Path('.') / '.env')

# Imports
from dp import fetch_medical_data
from parser import parse_row
from scoring import score_chronic_row, compute_final_proposer_score
from engine import classify_row


OUTPUT_DIR = "output"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "results.json")

# GLOBAL MERGE KEYS
GLOBAL_KEYS = set([
    "adherence",

    # surgery
    "no_surgery",
    "surgery_minor",
    "surgery_major",
    "surgery_critical",
    "pending_minor_surgery",
    "pending_major_surgery",
    "multiple_major",

    # accidents
    "accident_major_recent",
    "accident_minor_old",

    # hospital
    "hospital_none",
    "hospital_5yr",
    "hospital_2to5",
    "hospital_recent_major",
    "hospital_icu_multiple",

    # off-work
    "offwork_none",
    "offwork_1to2",
    "offwork_3plus",
])

# MERGE FLAGS ACROSS ROWS
def merge_global_flags(global_dict, row_dict):

    # initialize
    for k in GLOBAL_KEYS:
        global_dict.setdefault(k, False)

    # OR merge
    for k in GLOBAL_KEYS:
        if row_dict.get(k):
            global_dict[k] = True

    # adherence logic
    if "adherence" in row_dict:
        v = str(row_dict["adherence"]).lower()
        if v in ["false", "0", "no"]:
            global_dict["adherence"] = False
        elif v in ["true", "1", "yes", "full"]:
            if global_dict["adherence"] is not False:
                global_dict["adherence"] = True

    return global_dict

# ENFORCE DEFAULTS IF NONE SET
def enforce_global_defaults(global_flags):

    # Surgery default
    surgery_keys = [
        "surgery_minor", "surgery_major", "surgery_critical",
        "pending_minor_surgery", "pending_major_surgery", "multiple_major"
    ]
    if not any(global_flags.get(k) for k in surgery_keys):
        global_flags["no_surgery"] = True

    # Hospital default
    hospital_keys = [
        "hospital_5yr", "hospital_2to5",
        "hospital_recent_major", "hospital_icu_multiple"
    ]
    if not any(global_flags.get(k) for k in hospital_keys):
        global_flags["hospital_none"] = True

    # Off-work default
    offwork_keys = ["offwork_1to2", "offwork_3plus"]
    if not any(global_flags.get(k) for k in offwork_keys):
        global_flags["offwork_none"] = True

    # adherence default
    if "adherence" not in global_flags or global_flags["adherence"] is None:
        global_flags["adherence"] = True

    return global_flags

# MAIN EXECUTION
def main():
    print("Fetching medical data...")
    df = fetch_medical_data()

    if df.empty:
        print("❌ No data found.")
        return

    print(f"Fetched {len(df)} rows.")

    grouped = defaultdict(list)

    # Group by proposer_id
    for _, row in df.iterrows():
        parsed = parse_row(row.to_dict())
        grouped[parsed["proposer_id"]].append(parsed)

    final_output = {}

    # PROCESS PER PROPOSER
    for proposer_id, rows in grouped.items():

        chronic_sum = 0
        global_flags = {}
        row_outputs = []

        for r in rows:

            # 1. chronic condition scoring (per row)
            chronic = score_chronic_row(r)
            chronic_sum += chronic["chronic_total"]

            # 2. merge global flags across all rows
            merge_global_flags(global_flags, r)

            # 3. YAML severity classification
            cls = classify_row(r["category_id"], r)

            # 4. Cleaned minimal output row
            row_outputs.append({
                "severity": cls["severity"],
                "severity_description": cls["description"],
                "severity_rule": cls["rule_name"],
                "chronic_score": chronic["chronic_total"],
                "chronic_breakdown": [
                    {
                        "name": c["name"],
                        "severity": c["severity"],
                        "condition_total": c["condition_total"]
                    }
                    for c in chronic["breakdown"]
                ]
            })

        # 5. enforce defaults & compute final score
        global_flags = enforce_global_defaults(global_flags)
        final_score = compute_final_proposer_score(chronic_sum, global_flags)
        capped_final_score = min(final_score["final_total_score"], 43)
        final_output[str(proposer_id)] = {
        "proposer_id": proposer_id,
        "rows": row_outputs,
        "final_total_score": capped_final_score
}


        # 6. FINAL CLEAN OUTPUT
        final_output[str(proposer_id)] = {
            "proposer_id": proposer_id,
            "rows": row_outputs,
            "final_total_score": final_score["final_total_score"]
        }

    # Save JSON
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=False)

    print(f"🎉 DONE! Output saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
