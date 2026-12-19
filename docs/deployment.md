# Deployment Guide (Step 30)

The platform ships as a single container image that can run either service (API or
reviewer portal). SQLite keeps it self-contained; scaling to Postgres is localized to
the service layer (see ADR 0002).

## Local (no container)

```bash
pip install -r requirements.txt
python scripts/setup_all.py && python scripts/process.py && python scripts/enrich.py
python scripts/run_api.py --port 8000          # API  -> http://127.0.0.1:8000/docs
streamlit run src/claims_intake/portal/app.py  # portal
```

## Docker (single image)

```bash
docker build -t claims-intake .
docker run -p 8000:8000 claims-intake           # API, builds + processes the DB on start
```

## Docker Compose (API + portal together)

```bash
# optional: put CLAIMS_* vars in a .env file next to docker-compose.yml
docker compose up --build
# API    -> http://localhost:8000/docs
# portal -> http://localhost:8501
```

Both services share a named volume (`claims_data`) so they see the same database.

## Security hardening (before exposing beyond localhost)

- **API key**: set `CLAIMS_API_KEY=<something-strong>`. Every endpoint except `/health`
  then requires an `X-API-Key` header. Unset = open (single-reviewer prototype default).
- **CORS**: set `CLAIMS_CORS_ORIGINS=https://your-frontend` (comma-separated) instead of
  the permissive `*` default.
- **Secrets**: pass keys via environment / a secrets manager, never commit `.env`
  (it is git- and docker-ignored).
- **TLS & workers**: run behind a reverse proxy (nginx/Caddy) for HTTPS; scale the API
  with `uvicorn ... --workers N` or gunicorn with uvicorn workers.

## Scaling notes

- **Database**: SQLite suits a single instance. For multi-instance / high write
  concurrency, reimplement `api/service.py`'s data access against Postgres — routers,
  schemas, and the portal are unaffected.
- **Auth/roles**: implement real identity in `api/security.py::get_current_user`
  (JWT/OAuth); endpoints already carry a `User` with a `Role`.
- **Embeddings/LLM**: `template` + `local` need no network. For `groq`/`minilm`, provide
  the relevant keys/models via environment; add `sentence-transformers` to the image if
  MiniLM search is wanted in-container.

## Evaluation

```bash
python scripts/evaluate.py     # writes data/outputs/evaluation_report.json
```
