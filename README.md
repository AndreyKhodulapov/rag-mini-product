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

`POST /documents` checks the PDF header and accepts files up to 10 MB (10,000,000 bytes). It returns `201 Created` with the document ID, stored filename, original filename, and size. The upload writes `<id>.pdf` and a companion `<id>.json` with `original_filename` and an initially null `text_length` in `knowledge_base/` on the host. The endpoint returns `413` for oversized uploads and `415` for files without a PDF header.

## List processed documents

```sh
curl http://localhost:8000/documents
```

`GET /documents` returns a JSON array sorted by `original_filename`. Each item includes `text_length`, the number of characters in the cleaned Markdown before the final newline.

```json
[
  {"original_filename": "Guide.pdf", "text_length": 1250},
  {"original_filename": "Отчёт.pdf", "text_length": 3460}
]
```

A document appears once the worker has published its Markdown and recorded the text length. If no processed documents have a recorded original filename, the endpoint returns `[]`.

## Convert PDFs to Markdown

Start the API and the worker with a shared `knowledge_base/` directory from the project root.

```sh
mkdir -p knowledge_base
RAG_UID="$(id -u)" RAG_GID="$(id -g)" docker compose up --build
```

To run the worker locally, install Tesseract with Russian and English language data and use the project's virtual environment. These commands use Homebrew on macOS.

```sh
brew install tesseract tesseract-lang
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.worker
```

If you have downloaded the language data separately, set `TESSDATA_PREFIX` to the directory containing `rus.traineddata` and `eng.traineddata`. The Docker image includes both languages.

The worker scans immediately on startup and picks one PDF per pass. It waits 60 seconds by default after processing or an empty scan. Set `PDF_POLL_INTERVAL_SECONDS` to change the interval. The worker extracts digital text and runs OCR on pages with visual content and no text layer. It normalizes line endings and blank lines, collapses horizontal whitespace on OCR pages, and joins likely prose continuations. It removes repeated page-number footers and writes one `<id>.md` file without page markers. Pages without text are skipped.

Cleanup keeps link labels and removes their destinations and standalone web URLs. It removes common HTML tags and comments, turns `<br>` into spacing, and decodes HTML entities. It also removes underscore emphasis before joining wrapped text and drops dotted page references from the table of contents. Markdown tables and fenced code blocks are preserved.

After conversion, `<id>.json` stores `text_length` as the number of characters in the cleaned Markdown before the final file newline. A PDF placed directly in `knowledge_base/` without metadata gets `original_filename: null`. The worker removes the PDF after publishing the Markdown and updating its metadata. If conversion or publishing fails, the PDF stays in `knowledge_base/` and the worker logs the error.
