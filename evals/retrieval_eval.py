"""Retrieval recall@3: for every case whose truth lists required_rules, does rules.retrieve() put all of them
in its top 3? Built from the request alone (policy, effective date, changes), the seed policy's garaging state
and the email's date. No agent, no LLM.

    uv run python -m evals.retrieval_eval [--cases C-0058 C-0059]
"""
import argparse

import rules
from evals import score
from evals.intake_report import split_of
from evals.run import case_today

K = 3


def cases_with_rules():
    ids = sorted(p.name for p in score.CASES_DIR.iterdir() if (p / "meta.json").exists())
    return [case_id for case_id in ids if score.load_truth(case_id).get("required_rules")]


def request_from_truth(case_id, truth, policy_id):
    """The request fields only: what intake would hand the planner."""
    return {"case_id": case_id, "policy_id": policy_id, "effective_date": truth["expected_effective_date"],
            "changes": truth["expected_changes"]}


def evaluate(case_ids=None, k=K):
    rows = []
    for case_id in case_ids or cases_with_rules():
        truth = score.load_truth(case_id)
        policy_id = score.load_meta(case_id)["policy_id"]
        state = score.seed_state()[policy_id]["policy"]["garaging_state"]
        found = [r["section_id"] for r in rules.retrieve(request_from_truth(case_id, truth, policy_id), k=k,
                                                          state=state, today=case_today(case_id))]
        required = truth["required_rules"]
        rows.append({"case_id": case_id, "split": split_of(case_id), "required": required, "retrieved": found,
                     "hit": set(required) <= set(found)})
    return rows


def recall_line(label, rows):
    hits = sum(r["hit"] for r in rows)
    share = f" ({hits / len(rows):.0%})" if rows else ""
    return f"{label}: {hits}/{len(rows)}{share}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Retrieval recall@3 on cases with required_rules.")
    parser.add_argument("--cases", nargs="*", help="case ids (default: every case with required_rules)")
    args = parser.parse_args(argv)
    rows = evaluate(args.cases)
    for r in rows:
        print(f"{r['case_id']}  {r['split']:<4}  {'hit ' if r['hit'] else 'MISS'}  "
              f"required {' '.join(r['required'])}  top{K} {' '.join(r['retrieved'])}")
    print(recall_line(f"retrieval recall@{K}", rows))
    for split in ("dev", "test"):
        print(recall_line(f"  {split}", [r for r in rows if r["split"] == split]))
    return rows


if __name__ == "__main__":
    main()
