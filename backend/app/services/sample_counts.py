"""Optional, run-bound evidence. Never infer counts from rounded probabilities."""
import csv
import json
from pathlib import Path

from app.core.config import settings


def sample_counts(run_id, rules):
    data = Path(settings.artifacts_dir) / "data"
    expected = {rule.rule_id: rule for rule in rules}
    result = {r.rule_id: {"sample_count":r.sample_count, "seller_count":r.seller_count}
              for r in expected.values() if getattr(r, "run_id", None) == run_id and getattr(r, "sample_count", None)
              and getattr(r, "seller_count", None) is not None}
    if result:
        return result
    duplicates = set()
    try:
        manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8-sig"))
        if not isinstance(manifest, dict) or manifest.get("Run_ID") != run_id:
            return {}
        with (data / "3c_apriori_rules.csv").open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                rid = row["Rule_ID"]
                rule = expected.get(rid)
                if not rule:
                    continue
                if rid in duplicates:
                    result.pop(rid, None)
                    continue
                duplicates.add(rid)
                if (rule.run_id != run_id or row["Model_Version"] != rule.model_version
                        or row["Scope"] != rule.scope or row["Antecedent"] != rule.antecedents
                        or row["Consequent"] != rule.consequents):
                    continue
                total, n, both = (int(row[k]) for k in ("N_Complete_Case","N_Antecedent","N_Both"))
                if not (0 <= both <= n <= total and n > 0):
                    continue
                if abs(both/n-rule.confidence) > 0.000051 or abs(both/total-rule.support) > 0.000051:
                    continue
                result[rid] = {"sample_count": n, "seller_count": both}
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        return {}
    return result
