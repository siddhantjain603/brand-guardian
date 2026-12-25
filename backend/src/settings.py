"""
Runtime settings read from environment variables.

Functions (not module constants) so a value changed in the environment, or in a
test, takes effect without re-importing the module.
"""

import os

REQUIRED_ENV = (
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_CHAT_DEPLOYMENT",
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_API_KEY",
    "AZURE_SEARCH_INDEX_NAME",
    "AZURE_VI_ACCOUNT_ID",
    "AZURE_VI_LOCATION",
    "AZURE_SUBSCRIPTION_ID",
    "AZURE_RESOURCE_GROUP",
    "AZURE_VI_NAME",
)


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def max_video_seconds() -> int:
    """Longest video accepted (Azure Video Indexer is billed per minute)."""
    return _int("MAX_VIDEO_SECONDS", 600)


def vi_poll_seconds() -> int:
    return _int("VI_POLL_SECONDS", 30)


def vi_timeout_seconds() -> int:
    """Give up waiting for Video Indexer after this long."""
    return _int("VI_TIMEOUT_SECONDS", 1800)


def http_timeout_seconds() -> int:
    return _int("HTTP_TIMEOUT_SECONDS", 60)


def max_concurrent_audits() -> int:
    return _int("MAX_CONCURRENT_AUDITS", 2)


def chunk_chars() -> int:
    """Size of the transcript pieces used as retrieval queries."""
    return _int("RETRIEVAL_CHUNK_CHARS", 1500)


def rules_per_chunk() -> int:
    return _int("RULES_PER_CHUNK", 3)


def max_rules() -> int:
    return _int("MAX_RULES", 12)


def max_transcript_chars() -> int:
    return _int("MAX_TRANSCRIPT_CHARS", 24000)


def api_key() -> str | None:
    """If set, /audit requires this value in the X-API-Key header."""
    return os.getenv("API_KEY") or None


def missing_env() -> list[str]:
    """Names (never values) of required settings that are not set."""
    return [name for name in REQUIRED_ENV if not os.getenv(name)]
