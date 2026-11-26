"""Verify Titan retrieval and Nova review together on a fresh synthetic case."""
import json
import os
import sys
import tempfile
from pathlib import Path


def main():
    if not os.getenv("OPENROUTER_API_KEY"):
        raise SystemExit("Set OPENROUTER_API_KEY in this process to run live verification.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as data:
        os.environ.update(QUAY_MODE="openrouter", QUAY_TITAN_PROVIDER="openrouter",
                          QUAY_DATA=data, DATABASE_URL="", QUAY_FIXTURE_STAGE="revision",
                          QUAY_PROVIDER="local-receipts")
        import domain
        import review

        domain.seed_all()
        case = domain.view("harbour", "NQ")
        passed = True
        for building, action in [("A", "Refer to underwriter"), ("B", "Retain provisional approval")]:
            result = review.analyze(case, building)
            finding = result.get("finding", {})
            print(json.dumps(result, indent=2))
            passed &= result["status"] == "Waiting for reviewer" and finding.get("next_action") == action
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
