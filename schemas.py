from uuid import UUID

from pydantic import BaseModel


class UploadedDocument(BaseModel):
    id: UUID
    filename: str
    original_filename: str | None
    size_bytes: int
