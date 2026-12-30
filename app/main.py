from os import SEEK_END
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, HTTPException, UploadFile, status
from pydantic import ValidationError

from .constants import KNOWLEDGE_BASE, MAX_PDF_SIZE, MAX_REQUEST_SIZE, PDF_HEADER
from .schemas import DocumentMetadata, ProcessedDocument, UploadedDocument

app = FastAPI(title="RAG Mini Product")


@app.get("/documents")
def list_documents() -> list[ProcessedDocument]:
    documents = []
    for markdown_path in KNOWLEDGE_BASE.glob("*.md"):
        if not markdown_path.is_file():
            continue

        metadata_path = markdown_path.with_suffix(".json")
        try:
            metadata = DocumentMetadata.model_validate_json(metadata_path.read_bytes())
        except (FileNotFoundError, ValidationError):
            continue

        if metadata.text_length is not None and metadata.original_filename is not None:
            documents.append(
                ProcessedDocument(
                    original_filename=metadata.original_filename,
                    text_length=metadata.text_length,
                )
            )

    return sorted(documents, key=lambda document: document.original_filename)


@app.post(
    "/documents",
    status_code=status.HTTP_201_CREATED,
    max_body_size=MAX_REQUEST_SIZE,
    responses={
        413: {"description": "The upload exceeds the size limit"},
        415: {"description": "The uploaded file does not have a PDF header"},
    },
)
def upload_document(file: UploadFile) -> UploadedDocument:
    size_bytes = file.file.seek(0, SEEK_END)
    if size_bytes > MAX_PDF_SIZE:
        raise HTTPException(status_code=413, detail="PDF must be at most 10 MB")

    file.file.seek(0)
    if file.file.read(len(PDF_HEADER)) != PDF_HEADER:
        raise HTTPException(status_code=415, detail="Expected a PDF file")
    file.file.seek(0)

    document_id = uuid4()
    filename = f"{document_id}.pdf"
    metadata_path = KNOWLEDGE_BASE / f"{document_id}.json"
    KNOWLEDGE_BASE.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=KNOWLEDGE_BASE, prefix=".upload-") as temp_dir:
        temp_path = Path(temp_dir) / filename
        temp_metadata = Path(temp_dir) / metadata_path.name
        with temp_path.open("wb") as destination:
            copyfileobj(file.file, destination)
        metadata = DocumentMetadata(original_filename=file.filename)
        temp_metadata.write_text(metadata.model_dump_json() + "\n", encoding="utf-8")
        temp_metadata.replace(metadata_path)
        try:
            temp_path.replace(KNOWLEDGE_BASE / filename)
        except OSError:
            metadata_path.unlink(missing_ok=True)
            raise

    return UploadedDocument(
        id=document_id,
        filename=filename,
        original_filename=file.filename,
        size_bytes=size_bytes,
    )
