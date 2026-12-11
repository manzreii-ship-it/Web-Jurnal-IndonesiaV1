# JurnalScope V12 — Indonesian Journal & Article Explorer

Starter project built from scratch. It collects **open bibliographic metadata** from Crossref and OpenAlex, stores it in PostgreSQL (Neon-compatible), provides search, and exports CSV/XLSX.

## Important expectations
- The initial targets (15,000 articles and 8,000 journals) are **targets, not guaranteed results**. Public APIs may return fewer Indonesian journal records, rate-limit requests, or take longer than five minutes.
- The importer never invents records. It records actual metadata returned by providers.
- Metadata is not the same as full-text content. PDF/full text is linked only when a provider supplies an openly accessible URL.
- GitHub Actions scheduled workflows are best-effort and GitHub Free has usage limits. This is not a continuously running 24/7 server.
- For reliable persistence on Streamlit Community Cloud, configure a Neon PostgreSQL database. The app intentionally does not rely on ephemeral local SQLite storage.

## Data providers
1. Crossref REST API: works/article metadata. Crossref is queried for records mentioning Indonesia; relevance is imperfect and should be reviewed.
2. OpenAlex API: sources (journal/venue catalog) and works. An OpenAlex API key can be supplied as `OPENALEX_API_KEY`; check current provider terms and quotas.

## Setup
1. Create a GitHub repository and upload these files.
2. Create a free Neon PostgreSQL project and copy its connection string.
3. In GitHub repository Settings → Secrets and variables → Actions, add:
   - `DATABASE_URL` = Neon connection string
   - `OPENALEX_API_KEY` = optional OpenAlex key
4. In Streamlit Community Cloud, deploy `app.py` and add the same values under App → Settings → Secrets:
   ```toml
   DATABASE_URL = "postgresql://..."
   OPENALEX_API_KEY = ""
   ```
5. Run GitHub Actions → **JurnalScope Bootstrap** → Run workflow to start the initial import.
6. The scheduled workflow runs every 6 hours by default. Change the cron only after checking GitHub's current free-minute limits.

## Local run
```bash
pip install -r requirements.txt
export DATABASE_URL='postgresql://...'
streamlit run app.py
```

## Initial import
The bootstrap workflow requests up to 15,000 Crossref works and up to 8,000 OpenAlex sources, in pages. Actual counts depend on API availability and the number of matching Indonesian records. The process is resumable by provider cursor/page and deduplicates records using DOI / provider ID / normalized ISSN.

## Project structure
- `app.py`: Streamlit search dashboard and exports
- `backend/db.py`: schema and database operations
- `backend/collect.py`: provider ingestion
- `.github/workflows/bootstrap.yml`: manual + scheduled importer
- `requirements.txt`: dependencies
- `.env.example`: local configuration example
