import argparse
import json
from pathlib import Path

from evals.score import score_intake


def split_of(case_id):
    return "dev" if int(case_id.split("-")[-1]) % 2 else "test"


def main():
    parser = argparse.ArgumentParser(prog="python -m evals.intake_report")
    parser.add_argument("dir")
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    args = parser.parse_args()

    totals = {"correct": 0, "flagged": 0, "confident_error": 0, "review_expected": 0, "review_found": 0}
    for path in sorted(Path(args.dir).glob("*.json")):
        case_id = path.stem
        if args.split != "all" and split_of(case_id) != args.split:
            continue
        result = score_intake(case_id, json.loads(path.read_text()))
        for key in totals:
            totals[key] += result[key]
        print(
            f"{case_id}  correct {result['correct']}  flagged {result['flagged']}  "
            f"confident_error {result['confident_error']}  review {result['review_found']}/{result['review_expected']}"
        )
        for error in result["errors"]:
            print(f"    {error}")

    fields = totals["correct"] + totals["flagged"] + totals["confident_error"]
    print(f"field accuracy {totals['correct']}/{fields}")
    print(f"confident errors {totals['confident_error']}")
    print(f"review recall {totals['review_found']}/{totals['review_expected']}")


if __name__ == "__main__":
    main()
