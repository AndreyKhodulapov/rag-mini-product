from pathlib import Path

KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "knowledge_base"
MAX_PDF_SIZE = 10_000_000
MAX_REQUEST_SIZE = MAX_PDF_SIZE + 64 * 1024  # Allow for multipart headers and boundaries.
PDF_HEADER = b"%PDF-"
DEFAULT_PDF_POLL_INTERVAL_SECONDS = 60
