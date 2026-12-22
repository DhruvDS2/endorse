import argparse
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from intake.extract import Spend, SpendCapExceeded, extract, needs_review

ROOT = Path(__file__).resolve().parent.parent


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(prog="python -m intake")
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--out", help="output directory")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cases_dir = ROOT / "data" / "cases"
    if args.cases:
        ids = [c.strip() for c in args.cases.split(",") if c.strip()]
    else:
        ids = sorted(p.name for p in cases_dir.iterdir() if p.is_dir())
    out = Path(args.out) if args.out else ROOT / "data" / "runs" / "intake" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    dry_run = args.dry_run or os.environ.get("INTAKE_DRY_RUN") == "1"

    spend = Spend()
    for case_id in ids:
        try:
            request = extract(cases_dir / case_id, spend=spend, dry_run=dry_run)
        except SpendCapExceeded as err:
            print(f"{case_id}  stopped: {err}")
            break
        (out / f"{case_id}.json").write_text(request.model_dump_json(indent=2))
        review = needs_review(request)
        print(f"{case_id}  review: {', '.join(review) if review else '-'}")
    print(f"total cost ${spend.total:.4f}  ->  {out}")


if __name__ == "__main__":
    main()
