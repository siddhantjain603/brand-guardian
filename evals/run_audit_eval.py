"""
Checks the auditor (retrieval + model) on a few labelled, synthetic transcripts.
Skips the video steps, so it costs a few model calls and no Video Indexer minutes.

Needs the real Azure settings in .env and an already indexed knowledge base:
    uv run python -m backend.scripts.index_documents
    uv run python -m evals.run_audit_eval

A case passes when the status matches the label (PASS vs FAIL/REVIEW counts as
"flagged") and, for flagged cases, at least one finding mentions an expected keyword.
Five cases are a smoke test, not a benchmark: do not quote it as accuracy.
"""

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

CASES = Path(__file__).with_name("audit_cases.json")


def judge(case: dict, state: dict) -> dict:
    status = state.get("final_status")
    flagged = status in ("FAIL", "REVIEW")
    expect_flag = case["expect"] != "PASS"
    text = " ".join(
        f"{f.get('category', '')} {f.get('description', '')}" for f in state.get("compliance_results", [])
    ).lower()
    keyword_ok = (not expect_flag) or any(k in text for k in case["keywords"])
    return {
        "id": case["id"],
        "expected": case["expect"],
        "got": status,
        "findings": len(state.get("compliance_results", [])),
        "passed": status != "ERROR" and flagged == expect_flag and keyword_ok,
    }


def main() -> int:
    from backend.src.graph.nodes import audit_content_node

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        state = audit_content_node({"transcript": case["transcript"], "ocr_text": [], "video_metadata": {}})
        rows.append(judge(case, state))
        print(rows[-1])
    ok = sum(r["passed"] for r in rows)
    print(f"\n{ok}/{len(rows)} cases behaved as labelled")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
