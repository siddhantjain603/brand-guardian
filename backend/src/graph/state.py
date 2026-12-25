import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict


# 1. Schema for a single compliance finding
class ComplianceIssue(TypedDict, total=False):
    category: str            # e.g. "FTC_DISCLOSURE"
    description: str         # What the violation is
    severity: str            # "CRITICAL" | "WARNING"
    timestamp: Optional[str] # "MM:SS" where it happens in the video, if known
    source: Optional[str]    # Rule document the finding is based on, e.g. "youtube-ad-specs.pdf p.3"


# 2. Global graph state
class VideoAuditState(TypedDict):
    """Data schema for the LangGraph execution context."""

    # --- Input ---
    video_url: str
    video_id: str

    # --- Ingestion & extraction ---
    video_metadata: Dict[str, Any]  # e.g. {"duration": 15, "platform": "youtube"}
    transcript: Optional[str]       # speech-to-text, one "[MM:SS] text" line per segment
    ocr_text: List[str]             # on-screen text, "[MM:SS] text"

    # --- Analysis output ---
    # operator.add lets several nodes append findings
    compliance_results: Annotated[List[ComplianceIssue], operator.add]

    # --- Final deliverables ---
    # PASS   no findings
    # REVIEW only WARNING findings (a human should look)
    # FAIL   at least one CRITICAL finding
    # ERROR  the audit could not be completed (see `errors`); NOT a verdict on the video
    final_status: str
    final_report: str               # Markdown summary

    # --- Observability ---
    errors: Annotated[List[str], operator.add]
