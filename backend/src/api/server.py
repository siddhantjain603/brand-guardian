"""FastAPI server: POST /audit runs the indexer -> auditor graph for one YouTube URL."""

import logging
import secrets
from pathlib import Path
import threading
import uuid
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, field_validator

# .env fills in values that are not already set; real environment variables win.
load_dotenv()

from backend.src import settings  # noqa: E402
from backend.src.api.telemetry import setup_telemetry  # noqa: E402

setup_telemetry()

from backend.src.graph.workflow import app as compliance_graph  # noqa: E402
from backend.src.services.url_validation import validate_youtube_url  # noqa: E402

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api-server")

app = FastAPI(
    title="Brand Guardian AI API",
    description="Audits a YouTube video against brand and advertising compliance rules.",
    version="1.1.0",
)

# One audit costs Video Indexer minutes and model tokens, so only a few run at once.
_slots_lock = threading.Lock()
_active_audits = 0


class AuditRequest(BaseModel):
    video_url: str

    @field_validator("video_url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        try:
            return validate_youtube_url(value)
        except ValueError as e:
            raise ValueError(str(e)) from None


class ComplianceIssue(BaseModel):
    category: str
    severity: str
    description: str
    timestamp: Optional[str] = None
    source: Optional[str] = None


class AuditResponse(BaseModel):
    session_id: str
    video_id: str
    status: str  # PASS | REVIEW | FAIL | ERROR
    final_report: str
    compliance_results: List[ComplianceIssue]
    errors: List[str] = []


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    expected = settings.api_key()
    if expected is None:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key.")


def _acquire_slot() -> bool:
    global _active_audits
    with _slots_lock:
        if _active_audits >= settings.max_concurrent_audits():
            return False
        _active_audits += 1
        return True


def _release_slot() -> None:
    global _active_audits
    with _slots_lock:
        _active_audits = max(0, _active_audits - 1)


@app.post("/audit", response_model=AuditResponse, dependencies=[Depends(require_api_key)])
async def audit_video(request: AuditRequest):
    """
    Runs the audit. A finished audit returns 200 with status PASS / REVIEW / FAIL.
    If the audit could not be completed (bad video, Azure problem) it still returns
    200 with status ERROR and the reason in `errors` - an ERROR is not a FAIL.
    """
    if not _acquire_slot():
        raise HTTPException(status_code=429, detail="Too many audits running. Try again shortly.")

    session_id = str(uuid.uuid4())
    initial_inputs = {
        "video_url": request.video_url,
        "video_id": f"vid_{session_id[:8]}",
        "compliance_results": [],
        "errors": [],
    }
    logger.info("Starting audit %s", session_id)

    try:
        # The graph is blocking (downloads, polling), so keep it off the event loop.
        final_state = await run_in_threadpool(compliance_graph.invoke, initial_inputs)
    except Exception:
        logger.exception("Audit %s crashed", session_id)
        raise HTTPException(status_code=500, detail="Internal error while running the audit.")
    finally:
        _release_slot()

    return AuditResponse(
        session_id=session_id,
        video_id=final_state.get("video_id", initial_inputs["video_id"]),
        status=final_state.get("final_status", "ERROR"),
        final_report=final_state.get("final_report", "No report generated."),
        compliance_results=final_state.get("compliance_results", []),
        errors=final_state.get("errors", []),
    )


@app.get("/health")
async def health_check():
    """Reports which required settings are missing (names only, never values)."""
    missing = settings.missing_env()
    return {"status": "healthy" if not missing else "degraded", "ready": not missing, "missing_settings": missing}


FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "index.html"


@app.get("/", include_in_schema=False)
async def frontend():
    """Single-page UI for trying the API from a browser."""
    return FileResponse(FRONTEND)
