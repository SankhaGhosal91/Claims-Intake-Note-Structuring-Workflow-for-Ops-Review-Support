# Insurance Claims Intake Intelligence Platform — container image
FROM python:3.12-slim

# System packages: OCR (tesseract) + scanned-PDF rasterization (poppler)
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt pyproject.toml ./
COPY src ./src
# base deps + Groq backend client (OpenAI-compatible). sentence-transformers is
# optional (MiniLM); add it if you want semantic search in the image.
RUN pip install --no-cache-dir -r requirements.txt openai && pip install --no-cache-dir -e .

COPY . .
ENV PYTHONPATH=/app/src CLAIMS_DB_PATH=/app/data/db/claims_intake.db

# API on 8000, portal on 8501
EXPOSE 8000 8501
# default: build the DB (idempotent) then serve the API. Compose overrides per service.
CMD ["sh", "-c", "python scripts/setup_all.py && python scripts/process.py && uvicorn claims_intake.api:app --host 0.0.0.0 --port 8000"]
