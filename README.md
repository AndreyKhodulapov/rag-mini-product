# rag-mini-product
A RAG-based search over a knowledge base.

## Run with Docker

```sh
mkdir -p knowledge_base
docker build -t rag-mini-product .
docker run --rm --user "$(id -u):$(id -g)" -p 127.0.0.1:8000:8000 \
  --mount "type=bind,source=${PWD}/knowledge_base,target=/app/knowledge_base" \
  rag-mini-product
```

## Upload a PDF

Open Swagger UI at `http://localhost:8000/docs` or send a multipart request with the `file` field.

```sh
curl -F 'file=@document.pdf' http://localhost:8000/documents
```

`POST /documents` checks the PDF header and accepts files up to 10 MB (10,000,000 bytes). It returns `201 Created` with the document ID, stored filename, original filename, and size. Files are stored as `<id>.pdf` in `knowledge_base/` on the host. The endpoint returns `413` for oversized uploads and `415` for files without a PDF header.
