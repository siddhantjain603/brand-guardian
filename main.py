"""Command-line runner: python main.py <youtube-url>"""

import json
import logging
import sys
import uuid

from dotenv import load_dotenv

load_dotenv()

from backend.src.graph.workflow import app  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("brand-guardian-cli")


def run_audit(video_url: str) -> dict:
    session_id = str(uuid.uuid4())
    inputs = {
        "video_url": video_url,
        "video_id": f"vid_{session_id[:8]}",
        "compliance_results": [],
        "errors": [],
    }
    return app.invoke(inputs)


def print_report(state: dict) -> None:
    print("\n=== COMPLIANCE AUDIT REPORT ===")
    print(f"Video ID: {state.get('video_id')}")
    print(f"Status:   {state.get('final_status')}")
    results = state.get("compliance_results", [])
    print("\n[ FINDINGS ]")
    if not results:
        print("None.")
    for issue in results:
        when = f" @{issue['timestamp']}" if issue.get("timestamp") else ""
        print(f"- [{issue.get('severity')}] {issue.get('category')}{when}: {issue.get('description')}")
        if issue.get("source"):
            print(f"    rule: {issue['source']}")
    if state.get("errors"):
        print("\n[ ERRORS ]")
        print(json.dumps(state["errors"], indent=2))
    print("\n[ SUMMARY ]")
    print(state.get("final_report"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python main.py <youtube-url>")
    print_report(run_audit(sys.argv[1]))
