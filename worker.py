import logging
import re
from filecmp import cmp
from os import fsync, getenv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

import pymupdf
import pymupdf4llm

from constants import DEFAULT_PDF_POLL_INTERVAL_SECONDS, KNOWLEDGE_BASE
from schemas import DocumentMetadata

logger = logging.getLogger(__name__)

MARKDOWN_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
HORIZONTAL_SPACE = re.compile(r"[ \t]+")


def clean_page_text(text: str, *, from_ocr: bool) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned_lines = []
    fence = ""
    pending_blank = False
    for line in lines:
        if not fence and not line.strip():
            pending_blank = bool(cleaned_lines)
            continue

        if pending_blank:
            cleaned_lines.append("")
            pending_blank = False

        if from_ocr:
            line = HORIZONTAL_SPACE.sub(" ", line.strip())
        elif match := MARKDOWN_FENCE.match(line):
            marker, rest = match.groups()
            if not fence:
                fence = marker
            elif marker.startswith(fence) and not rest.strip():
                fence = ""
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines)


def convert_pdf(pdf_path: Path) -> Path:
    markdown_path = pdf_path.with_suffix(".md")
    metadata_path = pdf_path.with_suffix(".json")

    with TemporaryDirectory(dir=pdf_path.parent, prefix=".convert-") as temp_dir:
        temp_path = Path(temp_dir) / "document.md"
        temp_metadata = Path(temp_dir) / "document.json"
        with pymupdf.open(pdf_path) as pdf:
            if not pdf.is_pdf or pdf.needs_pass or pdf.is_repaired:
                raise ValueError("Expected an intact, readable PDF")

            page_text = {}
            digital_pages = []
            ocr_pages = set()
            for page in pdf:
                page_number = page.number + 1
                text = page.get_text(sort=True)
                if text.strip():
                    digital_pages.append(page.number)
                elif page.get_image_info() or page.get_drawings():
                    logger.info("Running OCR on page %s of %s", page_number, pdf_path.name)
                    ocr_page = page.get_textpage_ocr(language="rus+eng", dpi=300, full=True)
                    text = page.get_text(textpage=ocr_page, sort=True)
                    ocr_pages.add(page_number)
                    if not text.strip():
                        logger.warning("OCR found no text on page %s of %s", page_number, pdf_path.name)
                if text.strip():
                    page_text[page_number] = text

            if not page_text:
                raise ValueError("No text found in the PDF after extraction and OCR")

            if digital_pages:
                chunks = pymupdf4llm.to_markdown(
                    pdf, pages=digital_pages, page_chunks=True, ignore_images=True
                )
                for chunk in chunks:
                    text = chunk["text"]
                    if text.strip():
                        page_text[chunk["metadata"]["page"]] = text

            text_length = 0
            with temp_path.open("w", encoding="utf-8") as output:
                for page_number, text in sorted(page_text.items()):
                    text = clean_page_text(text, from_ocr=page_number in ocr_pages)
                    output.write(f"<!-- page: {page_number} -->\n\n{text}\n\n")
                    text_length += len(text)
                output.flush()
                fsync(output.fileno())

        try:
            metadata = DocumentMetadata.model_validate_json(metadata_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            metadata = DocumentMetadata()
        metadata.text_length = text_length
        with temp_metadata.open("w", encoding="utf-8") as output:
            output.write(metadata.model_dump_json() + "\n")
            output.flush()
            fsync(output.fileno())

        try:
            markdown_path.hardlink_to(temp_path)
        except FileExistsError:
            # A retry can finish cleanup if the previous run already published the same Markdown.
            if (
                markdown_path.is_symlink()
                or not markdown_path.is_file()
                or not cmp(temp_path, markdown_path, shallow=False)
            ):
                raise FileExistsError(f"Different Markdown already exists at {markdown_path}") from None

        temp_metadata.replace(metadata_path)
        pdf_path.unlink(missing_ok=True)

    return markdown_path


def run_worker(poll_interval_seconds: int) -> None:
    KNOWLEDGE_BASE.mkdir(parents=True, exist_ok=True)
    logger.info("Watching %s every %s seconds", KNOWLEDGE_BASE, poll_interval_seconds)
    last_attempted = None

    while True:
        pdf_files = sorted(
            path
            for path in KNOWLEDGE_BASE.iterdir()
            if path.suffix.lower() == ".pdf" and not path.is_symlink() and path.is_file()
        )
        if pdf_files:
            # Rotate after failures so an unreadable PDF cannot block the rest of the queue.
            pdf_path = next(
                (path for path in pdf_files if last_attempted is None or path > last_attempted),
                pdf_files[0],
            )
            last_attempted = pdf_path
            logger.info("Converting %s", pdf_path.name)
            try:
                markdown_path = convert_pdf(pdf_path)
                logger.info("Saved %s and removed %s", markdown_path.name, pdf_path.name)
            except Exception:
                logger.exception("Could not finish processing %s", pdf_path.name)

        sleep(poll_interval_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        interval = int(getenv("PDF_POLL_INTERVAL_SECONDS", str(DEFAULT_PDF_POLL_INTERVAL_SECONDS)))
        if interval < 1:
            raise ValueError
    except ValueError:
        raise SystemExit("PDF_POLL_INTERVAL_SECONDS must be a positive integer") from None

    try:
        run_worker(interval)
    except KeyboardInterrupt:
        logger.info("Worker stopped")
