# engine.py

import os
import yaml

RULES_DIR = "rules"

def load_yaml_for_category(category_id):
    path = os.path.join(RULES_DIR, f"category_{category_id}.yaml")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def check_condition(value, rule):
    rule = str(rule).lower()
    v = str(value).lower()

    try:
        if rule.startswith("<="): return float(value) <= float(rule[2:])
        if rule.startswith(">="): return float(value) >= float(rule[2:])
        if rule.startswith("<"):  return float(value) < float(rule[1:])
        if rule.startswith(">"):  return float(value) > float(rule[1:])
    except:
        pass

    return v == rule

def evaluate_conditions(data, cond_block):
    if "all" in cond_block:
        return all(check_condition(data.get(k), v)
                   for cond in cond_block["all"] for k, v in cond.items())
    if "any" in cond_block:
        return any(check_condition(data.get(k), v)
                   for cond in cond_block["any"] for k, v in cond.items())
    return False

def classify_row(category_id, parsed):
    y = load_yaml_for_category(category_id)
    rules = y.get("rules", [])
    fallback = y.get("options", {}).get("fallback", {})

    for r in rules:
        if evaluate_conditions(parsed, r.get("conditions", {})):
            return {
                "severity": r.get("severity"),
                "description": r.get("description"),
                "rule_name": r.get("name")
            }

    return {
        "severity": fallback.get("severity", "mild"),
        "description": fallback.get("description", "fallback"),
        "rule_name": "fallback"
    }
