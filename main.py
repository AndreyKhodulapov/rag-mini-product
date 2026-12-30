from os import SEEK_END
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, HTTPException, UploadFile, status

from constants import KNOWLEDGE_BASE, MAX_PDF_SIZE, MAX_REQUEST_SIZE, PDF_HEADER
from schemas import UploadedDocument

app = FastAPI(title="RAG Mini Product")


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
    KNOWLEDGE_BASE.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=KNOWLEDGE_BASE, prefix=".upload-") as temp_dir:
        temp_path = Path(temp_dir) / filename
        with temp_path.open("wb") as destination:
            copyfileobj(file.file, destination)
        temp_path.replace(KNOWLEDGE_BASE / filename)

    return UploadedDocument(
        id=document_id,
        filename=filename,
        original_filename=file.filename,
        size_bytes=size_bytes,
    )
