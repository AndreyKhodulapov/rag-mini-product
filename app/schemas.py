from uuid import UUID

from pydantic import BaseModel


class UploadedDocument(BaseModel):
    id: UUID
    filename: str
    original_filename: str | None
    size_bytes: int


class ProcessedDocument(BaseModel):
    original_filename: str
    text_length: int


class DocumentMetadata(BaseModel):
    original_filename: str | None = None
    text_length: int | None = None
